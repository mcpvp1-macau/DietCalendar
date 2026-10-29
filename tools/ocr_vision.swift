import Foundation
import CoreGraphics
import ImageIO
import Vision

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data("\(message)\n".utf8))
    exit(1)
}

let arguments = Array(CommandLine.arguments.dropFirst())
guard arguments.count == 1 || arguments.count == 3 else {
    fail("Usage: ocr-vision IMAGE [--rotate 0|90|180|270]")
}
let rotation = arguments.count == 3 ? arguments[2] : "0"
guard arguments.count == 1 || arguments[1] == "--rotate" else {
    fail("Usage: ocr-vision IMAGE [--rotate 0|90|180|270]")
}
let orientation: CGImagePropertyOrientation
switch rotation {
case "0": orientation = .up
case "90": orientation = .right
case "180": orientation = .down
case "270": orientation = .left
default: fail("Rotation must be 0, 90, 180, or 270")
}

let url = URL(fileURLWithPath: arguments[0])
guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
    fail("Could not read image: \(arguments[0])")
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.usesLanguageCorrection = true
request.minimumTextHeight = 0.01

do {
    try VNImageRequestHandler(cgImage: image, orientation: orientation, options: [:]).perform([request])
    let lines: [[String: Any]] = (request.results ?? []).compactMap { observation in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        return ["text": candidate.string, "confidence": candidate.confidence,
                "box": [box.origin.x, box.origin.y, box.width, box.height]]
    }
    let output = try JSONSerialization.data(withJSONObject: ["lines": lines, "engine": "vision"])
    FileHandle.standardOutput.write(output)
    FileHandle.standardOutput.write(Data("\n".utf8))
} catch {
    fail("Vision OCR failed: \(error)")
}
