from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Cue(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(max_length=1024)
    original: str | None = Field(None, max_length=1024)
    words: list[float] = Field(default_factory=list, max_length=1024)

    @model_validator(mode="after")
    def bounds(self):
        if self.end <= self.start:
            raise ValueError("Caption end must follow the start")
        return self


CaptionTheme = Literal["classic", "impact", "editorial", "boxed", "spotlight", "newsroom"]


class Style(BaseModel):
    pushIn: bool = False
    theme: CaptionTheme = "classic"
    ratio: Literal["9:16", "4:5", "1:1"] = "9:16"
    layout: Literal[
        "fit", "fill", "stack", "blur", "stage", "reaction", "slides", "night", "action", "detail"
    ] = "fit"
    x: int = Field(50, ge=0, le=100)
    captions: Literal["off", "burn", "srt", "word"] = "off"
    motion: Literal["pop", "none", "reveal", "pulse"] = "none"
    size: int = Field(18, ge=10, le=30)
    color: Literal["white", "yellow", "cyan"] = "white"
    position: Literal["bottom", "lower", "middle", "top"] = "bottom"
    master: bool = False
    volume: int = Field(100, ge=0, le=100)


class Focus(BaseModel):
    glide: bool = False
    time: float = Field(ge=0, allow_inf_nan=False)
    x: int = Field(ge=0, le=100)


class Skip(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    reason: Literal["pause", "filler", "story"]


class Edit(Style):
    bed: str = Field("", pattern="^(bach-keys|bach-bells|grieg|beethoven|[a-f0-9]{64})?$")
    bedVolume: int = Field(20, ge=0, le=100)
    duck: bool = True
    denoise: bool = False
    voice: str = Field("", pattern="^([a-f0-9]{64})?$")
    sweep: bool = False
    cuts: list[Skip] = Field(default_factory=list, max_length=16)
    headline: str = Field("", max_length=80)
    focus: list[Focus] = Field(default_factory=list, max_length=16)
    start: float = Field(ge=0)
    end: float = Field(gt=0, allow_inf_nan=False)
    cues: list[Cue] = Field(default_factory=list, max_length=20000)

    @model_validator(mode="after")
    def bounds(self):
        if self.end - self.start < 0.1:
            raise ValueError("Choose at least 0.1 seconds")
        previous = self.start
        for cut in self.cuts:
            if not previous <= cut.start < cut.end <= self.end:
                raise ValueError("Pacing cuts must be ordered, separate and within your trim.")
            previous = cut.end
        if self.end - self.start - sum(c.end - c.start for c in self.cuts) < 0.1:
            raise ValueError("Keep at least 0.1 seconds of footage.")
        self.cues.sort(key=lambda c: c.start)
        for a, b in zip(self.cues, self.cues[1:]):
            if a.end > b.start:
                raise ValueError("Captions overlap at %.2f s. Adjust the cue times." % b.start)
        return self
