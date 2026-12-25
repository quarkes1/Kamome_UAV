"""One-class YOLO proposal model. QR corners are verified separately."""
import ctypes
import os
from pathlib import Path

import cv2 as cv
import numpy as np


class TensorRTModel:
    def __init__(self, filename):
        import tensorrt as trt

        self.cuda = ctypes.CDLL("libcudart.so")
        self.cuda.cudaMalloc.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_size_t]
        self.cuda.cudaFree.argtypes = [ctypes.c_void_p]
        self.cuda.cudaMemcpy.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
        ]
        self.runtime = trt.Runtime(trt.Logger(trt.Logger.WARNING))
        self.engine = self.runtime.deserialize_cuda_engine(Path(filename).read_bytes())
        if self.engine is None or self.engine.num_io_tensors != 2:
            raise ValueError("Invalid QR TensorRT engine")
        self.context = self.engine.create_execution_context()
        self.pointers = []
        self.bindings = {}
        try:
            for index in range(self.engine.num_io_tensors):
                name = self.engine.get_tensor_name(index)
                shape = tuple(self.engine.get_tensor_shape(name))
                mode = self.engine.get_tensor_mode(name)
                dtype = trt.nptype(self.engine.get_tensor_dtype(name))
                storage = np.empty(shape, dtype=dtype)
                pointer = ctypes.c_void_p()
                self.check_cuda(self.cuda.cudaMalloc(ctypes.byref(pointer), storage.nbytes))
                self.pointers.append(pointer)
                self.bindings[mode] = storage, pointer
            self.inputs = self.bindings[trt.TensorIOMode.INPUT]
            self.outputs = self.bindings[trt.TensorIOMode.OUTPUT]
            self.size = self.inputs[0].shape[-1]
        except Exception:
            self.close()
            raise

    @staticmethod
    def check_cuda(status):
        if status:
            raise RuntimeError(f"CUDA runtime error {status}")

    def __call__(self, image):
        host, device = self.inputs
        np.copyto(host, image)
        self.check_cuda(self.cuda.cudaMemcpy(device, host.ctypes.data, host.nbytes, 1))
        if not self.context.execute_v2([pointer.value for pointer in self.pointers]):
            raise RuntimeError("QR TensorRT inference failed")
        host, device = self.outputs
        self.check_cuda(self.cuda.cudaMemcpy(host.ctypes.data, device, host.nbytes, 2))
        return host

    def close(self):
        for pointer in self.pointers:
            self.cuda.cudaFree(pointer)
        self.pointers.clear()


class OnnxModel:
    def __init__(self, filename):
        from onnxruntime import InferenceSession, SessionOptions

        options = SessionOptions()
        options.intra_op_num_threads = 1
        self.session = InferenceSession(str(filename), sess_options=options,
                                        providers=["CPUExecutionProvider"])
        input_info, = self.session.get_inputs()
        self.name = input_info.name
        self.size = input_info.shape[-1]

    def __call__(self, image):
        output, = self.session.run(None, {self.name: image})
        return output

    def close(self):
        pass


class QRProposal:
    def __init__(self, model, confidence=.35):
        self.model = model
        self.confidence = confidence

    def __call__(self, bgr):
        height, width = bgr.shape[:2]
        size = self.model.size
        scale = min(size/width, size/height)
        fitted = cv.resize(bgr, (round(width*scale), round(height*scale)))
        dh, dw = size-fitted.shape[0], size-fitted.shape[1]
        top, left = dh//2, dw//2
        padded = cv.copyMakeBorder(fitted, top, dh-top, left, dw-left,
                                   cv.BORDER_CONSTANT, value=(114,114,114))
        image = cv.dnn.blobFromImage(padded, 1/255., swapRB=True)
        result = self.model(image)
        if result.ndim != 3 or result.shape[:2] != (1,5):
            raise ValueError("Unexpected QR YOLO output shape")
        rows = result[0].T
        x,y,w,h,score = rows[int(np.argmax(rows[:,4]))]
        if not np.isfinite((x,y,w,h,score)).all() or score<self.confidence or min(w,h)<=0:
            return []
        # Retain the quiet zone and size margin for four-corner verification.
        x0=max(0,int((x-.75*w-left)/scale))
        y0=max(0,int((y-.75*h-top)/scale))
        x1=min(width,int((x+.75*w-left)/scale)+1)
        y1=min(height,int((y+.75*h-top)/scale)+1)
        return [(x0,y0,x1,y1)] if x0<x1 and y0<y1 else []

    def close(self):
        self.model.close()


def configured_proposal():
    engine = os.getenv("KAMOME_QR_YOLO_ENGINE")
    onnx = os.getenv("KAMOME_QR_YOLO_ONNX")
    if engine:
        return QRProposal(TensorRTModel(engine))
    if onnx:
        return QRProposal(OnnxModel(onnx))
    return None
