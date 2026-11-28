// mklut <out.cube> : sample macOS's HLG BT.2020 -> Rec.709 conversion on a 65^3 grid
import Foundation
import CoreVideo
import VideoToolbox
let n = 65, W = n*n, H = n
func buf(_ p: CFString, _ t: CFString, _ m: CFString, _ fmt: OSType) -> CVPixelBuffer {
  var b: CVPixelBuffer?
  let r = CVPixelBufferCreate(nil, W, H, fmt, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &b)
  guard r == 0, let x = b else { fatalError("create \(r)") }
  CVBufferSetAttachment(x, kCVImageBufferColorPrimariesKey, p, .shouldPropagate)
  CVBufferSetAttachment(x, kCVImageBufferTransferFunctionKey, t, .shouldPropagate)
  CVBufferSetAttachment(x, kCVImageBufferYCbCrMatrixKey, m, .shouldPropagate)
  return x
}
let f = kCVPixelFormatType_64RGBALE
let src = buf(kCVImageBufferColorPrimaries_ITU_R_2020, kCVImageBufferTransferFunction_ITU_R_2100_HLG, kCVImageBufferYCbCrMatrix_ITU_R_2020, f)
let dst = buf(kCVImageBufferColorPrimaries_ITU_R_709_2, kCVImageBufferTransferFunction_ITU_R_709_2, kCVImageBufferYCbCrMatrix_ITU_R_709_2, f)
CVPixelBufferLockBaseAddress(src, [])
let s = CVPixelBufferGetBaseAddress(src)!.assumingMemoryBound(to: UInt16.self), ss = CVPixelBufferGetBytesPerRow(src)/2
for b in 0..<n { for g in 0..<n { for r in 0..<n {
  let o = b*ss + (g*n + r)*4
  s[o] = UInt16(r*65535/(n-1)); s[o+1] = UInt16(g*65535/(n-1)); s[o+2] = UInt16(b*65535/(n-1)); s[o+3] = 65535 } } }
CVPixelBufferUnlockBaseAddress(src, [])
var ses: VTPixelTransferSession?
var e = VTPixelTransferSessionCreate(allocator: nil, pixelTransferSessionOut: &ses); guard e == 0 else { fatalError("ses \(e)") }
VTSessionSetProperty(ses!, key: kVTPixelTransferPropertyKey_DestinationColorPrimaries, value: kCVImageBufferColorPrimaries_ITU_R_709_2)
VTSessionSetProperty(ses!, key: kVTPixelTransferPropertyKey_DestinationTransferFunction, value: kCVImageBufferTransferFunction_ITU_R_709_2)
VTSessionSetProperty(ses!, key: kVTPixelTransferPropertyKey_DestinationYCbCrMatrix, value: kCVImageBufferYCbCrMatrix_ITU_R_709_2)
e = VTPixelTransferSessionTransferImage(ses!, from: src, to: dst); guard e == 0 else { fatalError("xfer \(e)") }
CVPixelBufferLockBaseAddress(dst, .readOnly)
let d = CVPixelBufferGetBaseAddress(dst)!.assumingMemoryBound(to: UInt16.self), ds = CVPixelBufferGetBytesPerRow(dst)/2
var out = "LUT_3D_SIZE \(n)\n"
for b in 0..<n { for g in 0..<n { for r in 0..<n { let o = b*ds + (g*n + r)*4
  out += String(format: "%.6f %.6f %.6f\n", Double(d[o])/65535, Double(d[o+1])/65535, Double(d[o+2])/65535) } } }
try! out.write(toFile: CommandLine.arguments[1], atomically: true, encoding: .utf8)
