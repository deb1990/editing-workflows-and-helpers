// gpuconvert <in> <out.mov> <lut.cube> <h265|h264|prores> <bitrate> <progress file>
// BT.2020 YCbCr -> LUT -> Rec.709 on the GPU: hardware decode, Metal colour, hardware encode.
// Audio and timecode tracks are passed through untouched; rotation flag and metadata are kept.
import AVFoundation
import Metal
import VideoToolbox
let a = CommandLine.arguments
guard a.count == 7, let bitrate = Int(a[5]) else { print("usage"); exit(2) }
let codec = a[4]
func die(_ s: String) -> Never { FileHandle.standardError.write((s+"\n").data(using: .utf8)!); exit(1) }
let src = """
#include <metal_stdlib>
using namespace metal;
constexpr sampler cs(coord::normalized, address::clamp_to_edge, filter::linear);
constexpr sampler ls(coord::normalized, address::clamp_to_edge, filter::linear);
// p010 -> graded R'G'B' at integer luma position
static float3 grade(int2 p, texture2d<float> Y, texture2d<float> C, texture3d<float> L) {
  int2 sz = int2(Y.get_width(), Y.get_height()); p = clamp(p, int2(0), sz-1);
  float y = (Y.read(uint2(p)).r * 65535.0/64.0 - 64.0) / 876.0;
  float2 cpos = float2((float(p.x)/2.0 + 0.5) / C.get_width(), (float(p.y)+0.5) / float(sz.y));  // left-sited chroma
  float2 c = (C.sample(cs, cpos).rg * 65535.0/64.0 - 512.0) / 896.0;
  float r = y + 1.4746*c.y, b = y + 1.8814*c.x, g = (y - 0.2627*r - 0.0593*b)/0.678;
  float3 v = saturate(float3(r,g,b));
  float n = L.get_width();
  return L.sample(ls, (v*(n-1)+0.5)/n).rgb;
}
static float luma(float3 c) { return dot(c, float3(0.2126,0.7152,0.0722)); }
kernel void ky(texture2d<float> Y[[texture(0)]], texture2d<float> C[[texture(1)]], texture3d<float> L[[texture(2)]],
               texture2d<float, access::write> O[[texture(3)]], uint2 p[[thread_position_in_grid]]) {
  O.write(float4(round(luma(grade(int2(p),Y,C,L))*876.0+64.0)*64.0/65535.0), p);
}
kernel void kc(texture2d<float> Y[[texture(0)]], texture2d<float> C[[texture(1)]], texture3d<float> L[[texture(2)]],
               texture2d<float, access::write> O[[texture(3)]], uint2 p[[thread_position_in_grid]]) {
  bool half_h = O.get_height() < Y.get_height();      // 4:2:0 output averages two rows, 4:2:2 uses one
  float3 s = 0; int2 q = int2(p.x*2, half_h ? p.y*2 : p.y);
  int rows = half_h ? 2 : 1;
  for (int j=0;j<rows;j++) s += 0.25*grade(q+int2(-1,j),Y,C,L) + 0.5*grade(q+int2(0,j),Y,C,L) + 0.25*grade(q+int2(1,j),Y,C,L);
  s /= rows; float y = luma(s);
  float2 c = float2((s.b-y)/1.8556, (s.r-y)/1.5748);
  O.write(float4(round(c*896.0+512.0)*64.0/65535.0, 0, 0), p);
}
"""
let dev = MTLCreateSystemDefaultDevice()!, q = dev.makeCommandQueue()!
let lib = try! dev.makeLibrary(source: src, options: nil)
let py = try! dev.makeComputePipelineState(function: lib.makeFunction(name: "ky")!)
let pc = try! dev.makeComputePipelineState(function: lib.makeFunction(name: "kc")!)
var cache: CVMetalTextureCache?; CVMetalTextureCacheCreate(nil, nil, dev, nil, &cache)
// LUT
var n = 0; var px = [UInt16]()
for line in try! String(contentsOfFile: a[3], encoding: .utf8).split(separator: "\n") {
  if line.hasPrefix("LUT_3D_SIZE") { n = Int(line.split(separator: " ")[1])!; continue }
  let f = line.split(separator: " ").compactMap { Double($0) }
  if f.count == 3 { for v in f { px.append(UInt16((min(max(v,0),1)*65535).rounded())) }; px.append(65535) }
}
guard n > 1, px.count == n*n*n*4 else { die("bad LUT") }
let td = MTLTextureDescriptor(); td.textureType = .type3D; td.pixelFormat = .rgba16Unorm; td.width = n; td.height = n; td.depth = n
let lut = dev.makeTexture(descriptor: td)!
lut.replace(region: MTLRegionMake3D(0,0,0,n,n,n), mipmapLevel: 0, slice: 0, withBytes: px, bytesPerRow: n*8, bytesPerImage: n*n*8)
func tex(_ p: CVPixelBuffer, _ i: Int) -> CVMetalTexture {
  var t: CVMetalTexture?
  let r = CVMetalTextureCacheCreateTextureFromImage(nil, cache!, p, nil, i == 0 ? .r16Unorm : .rg16Unorm, CVPixelBufferGetWidthOfPlane(p,i), CVPixelBufferGetHeightOfPlane(p,i), i, &t)
  guard r == 0, let x = t else { die("texture \(r)") }; return x
}
let x420 = kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange, x422 = kCVPixelFormatType_422YpCbCr10BiPlanarVideoRange
let sem = DispatchSemaphore(value: 0)
Task {
  do { try await run() } catch { die("\(error)") }
  sem.signal()
}
sem.wait()

func run() async throws {
  let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
  guard let vt = try await asset.loadTracks(withMediaType: .video).first else { die("no video track") }
  let size = try await vt.load(.naturalSize), xf = try await vt.load(.preferredTransform)
  let scale = try await vt.load(.naturalTimeScale), fps = try await vt.load(.nominalFrameRate)
  guard let fd = try await vt.load(.formatDescriptions).first else { die("no format") }
  let fourcc = CMFormatDescriptionGetMediaSubType(fd)
  let isPR = [kCMVideoCodecType_AppleProRes422, kCMVideoCodecType_AppleProRes422HQ, kCMVideoCodecType_AppleProRes422LT, kCMVideoCodecType_AppleProRes422Proxy, kCMVideoCodecType_AppleProRes4444, kCMVideoCodecType_AppleProRes4444XQ].contains(fourcc)
  let W = Int(size.width), H = Int(size.height)

  let r = try AVAssetReader(asset: asset)
  let ro = AVAssetReaderTrackOutput(track: vt, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: isPR ? x422 : x420, kCVPixelBufferMetalCompatibilityKey as String: true])
  ro.alwaysCopiesSampleData = false; r.add(ro)

  let url = URL(fileURLWithPath: a[2]); try? FileManager.default.removeItem(at: url)
  let w = try AVAssetWriter(outputURL: url, fileType: .mov)
  w.movieTimeScale = 48000   // fine enough that audio edits are not rounded
  w.metadata = try await asset.load(.metadata)
  let c709: [String: Any] = [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2, AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2, AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2]
  var vs: [String: Any] = [AVVideoWidthKey: W, AVVideoHeightKey: H, AVVideoColorPropertiesKey: c709]
  switch codec {
  case "h265": vs[AVVideoCodecKey] = AVVideoCodecType.hevc
    vs[AVVideoCompressionPropertiesKey] = [AVVideoProfileLevelKey: kVTProfileLevel_HEVC_Main10_AutoLevel as String, AVVideoAverageBitRateKey: bitrate, AVVideoExpectedSourceFrameRateKey: Int(max(1, fps.rounded()))]
  case "h264": vs[AVVideoCodecKey] = AVVideoCodecType.h264
    vs[AVVideoCompressionPropertiesKey] = [AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel, AVVideoAverageBitRateKey: bitrate, AVVideoExpectedSourceFrameRateKey: Int(max(1, fps.rounded()))]
  case "prores": vs[AVVideoCodecKey] = AVVideoCodecType.proRes422HQ
  default: die("unknown codec") }
  let outFmt = codec == "prores" ? x422 : x420
  let wi = AVAssetWriterInput(mediaType: .video, outputSettings: vs)
  wi.transform = xf; wi.mediaTimeScale = scale; w.add(wi)
  let ad = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: wi, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: outFmt, kCVPixelBufferWidthKey as String: W, kCVPixelBufferHeightKey as String: H, kCVPixelBufferMetalCompatibilityKey as String: true, kCVPixelBufferIOSurfacePropertiesKey as String: [:] as [String: Any]])

  // pass-through tracks, each with its own reader so no track can stall another
  var pass: [(AVAssetReader, AVAssetReaderTrackOutput, AVAssetWriterInput)] = []
  for type in [AVMediaType.audio, .timecode] {
    for t in try await asset.loadTracks(withMediaType: type) {
      let pr = try AVAssetReader(asset: asset), po = AVAssetReaderTrackOutput(track: t, outputSettings: nil)
      let hint = try await t.load(.formatDescriptions).first
      let pi = AVAssetWriterInput(mediaType: type, outputSettings: nil, sourceFormatHint: hint)
      pi.marksOutputTrackAsEnabled = try await t.load(.isEnabled)
      guard pr.canAdd(po), w.canAdd(pi) else { die("cannot pass through a \(type.rawValue) track") }
      pr.add(po); w.add(pi); pass.append((pr, po, pi))
      if type == .timecode { wi.addTrackAssociation(withTrackOf: pi, type: AVAssetTrack.AssociationType.timecode.rawValue) }
    }
  }
  guard r.startReading() else { die("read: \(String(describing: r.error))") }
  for p in pass { guard p.0.startReading() else { die("read: \(String(describing: p.0.error))") } }
  guard w.startWriting() else { die("write: \(String(describing: w.error))") }
  w.startSession(atSourceTime: .zero)

  let group = DispatchGroup()
  for p in pass {
    group.enter()
    Thread.detachNewThread {
      while let sb = p.1.copyNextSampleBuffer() {
        while !p.2.isReadyForMoreMediaData { if w.status != .writing { die("write: \(String(describing: w.error))") }; usleep(500) }
        if CMSampleBufferGetNumSamples(sb) > 0, !p.2.append(sb) { die("append: \(String(describing: w.error))") }
      }
      if p.0.status == .failed { die("read: \(String(describing: p.0.error))") }
      p.2.markAsFinished(); group.leave()
    }
  }

  FileManager.default.createFile(atPath: a[6], contents: nil)
  let prog = FileHandle(forWritingAtPath: a[6])
  var pend: [(MTLCommandBuffer, CVPixelBuffer, CMTime, [Any])] = [], cnt = 0
  func flush(_ keep: Int) {
    while pend.count > keep {
      let x = pend.removeFirst(); x.0.waitUntilCompleted()
      if x.0.status != .completed { die("gpu: \(String(describing: x.0.error))") }
      while !wi.isReadyForMoreMediaData { if w.status != .writing { die("write: \(String(describing: w.error))") }; usleep(200) }
      if !ad.append(x.1, withPresentationTime: x.2) { die("append: \(String(describing: w.error))") }
      cnt += 1
      if cnt % 10 == 0 { prog?.write("out_time_us=\(Int(x.2.seconds * 1e6))\n".data(using: .utf8)!) }
    }
  }
  var more = true
  while more {
    autoreleasepool {
      guard let sb = ro.copyNextSampleBuffer() else { more = false; return }
      guard let ip = CMSampleBufferGetImageBuffer(sb) else { return }
      var op: CVPixelBuffer?
      CVPixelBufferPoolCreatePixelBuffer(nil, ad.pixelBufferPool!, &op)
      guard let o = op else { die("no output buffer") }
      for (k, v) in [(kCVImageBufferColorPrimariesKey, kCVImageBufferColorPrimaries_ITU_R_709_2), (kCVImageBufferTransferFunctionKey, kCVImageBufferTransferFunction_ITU_R_709_2), (kCVImageBufferYCbCrMatrixKey, kCVImageBufferYCbCrMatrix_ITU_R_709_2)] { CVBufferSetAttachment(o, k, v, .shouldPropagate) }
      let iy = tex(ip, 0), ic = tex(ip, 1), oy = tex(o, 0), oc = tex(o, 1)
      guard let cb = q.makeCommandBuffer(), let e = cb.makeComputeCommandEncoder() else { die("no command buffer") }
      e.setTexture(CVMetalTextureGetTexture(iy), index: 0); e.setTexture(CVMetalTextureGetTexture(ic), index: 1); e.setTexture(lut, index: 2)
      for (p, t) in [(py, oy), (pc, oc)] {
        let m = CVMetalTextureGetTexture(t)!
        e.setComputePipelineState(p); e.setTexture(m, index: 3)
        e.dispatchThreads(MTLSize(width: m.width, height: m.height, depth: 1), threadsPerThreadgroup: MTLSize(width: p.threadExecutionWidth, height: p.maxTotalThreadsPerThreadgroup / p.threadExecutionWidth, depth: 1))
      }
      e.endEncoding(); cb.commit()
      pend.append((cb, o, CMSampleBufferGetPresentationTimeStamp(sb), [iy, ic, oy, oc, sb]))
      flush(6)
    }
  }
  flush(0)
  if r.status != .completed { die("read: \(String(describing: r.error))") }
  guard cnt > 0 else { die("no frames") }
  wi.markAsFinished()
  await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in group.notify(queue: .global()) { c.resume() } }
  await w.finishWriting()
  if w.status != .completed { die("finish: \(String(describing: w.error))") }
}
