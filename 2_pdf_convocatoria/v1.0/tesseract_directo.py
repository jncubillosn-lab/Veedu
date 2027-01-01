"""Tesseract sin encender el programa en cada lectura: usa la misma librería que trae instalada (libtesseract-5.dll), abierta una sola vez.

Lee con el mismo motor, el mismo idioma y los mismos modos. Devuelve lo mismo que pytesseract.image_to_data: una fila por palabra.
Antes de cada recorte borra lo que haya aprendido del anterior, así que el orden en que se leen no cambia nada.
"""
import os, ctypes as C

class Motor:
    def __init__(s, programa, datos, idioma='spa'):
        carpeta = os.path.dirname(programa); os.add_dll_directory(carpeta); L = C.CDLL(os.path.join(carpeta, 'libtesseract-5.dll'))
        L.TessBaseAPICreate.restype = C.c_void_p; L.TessBaseAPIGetTsvText.restype = C.c_void_p; L.TessBaseAPIInit3.argtypes = [C.c_void_p, C.c_char_p, C.c_char_p]; L.TessDeleteText.argtypes = [C.c_void_p]
        L.TessBaseAPISetVariable.argtypes = [C.c_void_p, C.c_char_p, C.c_char_p]; L.TessBaseAPISetPageSegMode.argtypes = [C.c_void_p, C.c_int]; L.TessBaseAPISetImage.argtypes = [C.c_void_p, C.c_char_p] + [C.c_int] * 4
        L.TessBaseAPIRecognize.argtypes = [C.c_void_p, C.c_void_p]; L.TessBaseAPIGetTsvText.argtypes = [C.c_void_p, C.c_int]; L.TessBaseAPIClear.argtypes = L.TessBaseAPIClearAdaptiveClassifier.argtypes = [C.c_void_p]
        s.L, s.api = L, L.TessBaseAPICreate()
        if L.TessBaseAPIInit3(s.api, os.fsencode(datos), idioma.encode()): raise OSError('Tesseract no abrió sus datos')
        L.TessBaseAPISetVariable(s.api, b'debug_file', b'NUL')

    def leer(s, img, modo):
        """(bloque, párrafo, renglón), izquierda, arriba, ancho, alto y texto de cada palabra."""
        L, (h, w) = s.L, img.shape; L.TessBaseAPIClearAdaptiveClassifier(s.api); L.TessBaseAPISetPageSegMode(s.api, modo); L.TessBaseAPISetImage(s.api, img.tobytes(), w, h, 1, w)
        try:
            if L.TessBaseAPIRecognize(s.api, None): raise OSError('Tesseract no pudo leer el recorte')
            p = L.TessBaseAPIGetTsvText(s.api, 0)
            try: filas = C.string_at(p).decode('utf-8').split('\n')
            finally: L.TessDeleteText(p)
        finally: L.TessBaseAPIClear(s.api)
        F = [f.split('\t') for f in filas]; return [(tuple(map(int, f[2:5])), *map(int, f[6:10]), f[11]) for f in F if len(f) == 12 and f[11].strip()]
