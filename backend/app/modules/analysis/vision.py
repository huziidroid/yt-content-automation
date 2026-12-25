"""Sample public Apple Vision classifications locally, with bounded work per source."""

import sys

import cv2


def labels(image):
    if sys.platform != "darwin":
        return []
    import Foundation
    import objc
    import Vision

    with objc.autorelease_pool():
        ok, jpeg = cv2.imencode(".jpg", image)
        if not ok:
            return []
        data = Foundation.NSData.dataWithBytes_length_(jpeg.tobytes(), len(jpeg))
        options = Foundation.NSDictionary.dictionary()
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, options)
        request = Vision.VNClassifyImageRequest.alloc().init()
        ok, _ = handler.performRequests_error_([request], None)
        if not ok:
            return []
        return [
            str(r.identifier()).replace("_", " ")
            for r in request.results()[:6]
            if r.confidence() >= 0.28
        ]
