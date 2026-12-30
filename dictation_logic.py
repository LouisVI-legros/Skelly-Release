"""Pure local WAV validation and transcription text handling."""
import array, math, sys, wave

def audio_info(path):
    with wave.open(str(path),"rb") as wav:
        if wav.getnchannels()!=1 or wav.getsampwidth()!=2 or wav.getframerate()!=16000:
            raise ValueError("Format audio inattendu (16 kHz, mono, PCM 16 bits attendu).")
        frames=wav.getnframes()
        data=wav.readframes(frames)
    samples=array.array("h",data)
    if sys.byteorder!="little":samples.byteswap()
    duration=len(samples)/16000
    rms=math.sqrt(sum(v*v for v in samples)/len(samples)) if samples else 0
    return duration,rms

def text_from_file(path):
    return " ".join(path.read_text(encoding="utf-8").split())
