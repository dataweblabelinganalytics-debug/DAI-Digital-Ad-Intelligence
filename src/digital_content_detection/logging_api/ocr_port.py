"""Future OCR boundary. No providers constructed or network transport."""
from dataclasses import dataclass
from typing import Protocol
from .core import check,key

@dataclass(frozen=True)
class FrameRequest:
    version:str
    interval:tuple[int,int]
    authorized:tuple[int,int]
    frames:tuple[tuple[str,int],...]
    boxes:tuple[tuple[float,float,float,float],...]
    languages:tuple[str,...]
    preprocessing:str
    def cache_key(self,engine,model):
        a,b=self.interval
        check(self.authorized[0]<=a<b<=self.authorized[1] and self.frames and all(a<=t<b for _,t in self.frames),'OUTSIDE_SELECTION')
        check(all(0<=x<x+w<=1 and 0<=y<y+h<=1 for x,y,w,h in self.boxes),'INVALID_REGION')
        return key(self.version,self.interval,self.frames,self.boxes,self.languages,self.preprocessing,engine,model)

@dataclass(frozen=True)
class TextResult:
    text:str
    frame_ref:str
    timestamp:int
    source_box:tuple[float,float,float,float]
    score:float|None
    engine:str
    model:str
    preprocessing:str
    evidence_ref:str

class OcrProvider(Protocol):
    def recognize(self,request:FrameRequest)->list[TextResult]: ...
