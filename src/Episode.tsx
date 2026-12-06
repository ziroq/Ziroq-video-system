import React from "react";
import {
  AbsoluteFill, Audio, OffthreadVideo, Sequence, spring,
  staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import {Bill} from "./Bill";
import {timing} from "./timing";

const CardVisual: React.FC<{text: string}> = ({text}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps, config: {damping: 8, stiffness: 160}});
  return (
    <div style={{
      position: "absolute", top: 920, left: 0, width: 1080, height: 900,
      display: "flex", alignItems: "center", justifyContent: "center",
    }}>
      <div style={{
        fontSize: 140, fontWeight: 900, color: "#facc15", textAlign: "center",
        lineHeight: 1.05, padding: "0 40px",
        transform: `scale(${0.5 + 0.5 * s})`,
        textShadow: "6px 6px 0 #000",
      }}>{text}</div>
    </div>
  );
};

const CaptureVisual: React.FC = () => (
  <div style={{
    position: "absolute", top: 920, left: 0, width: 1080, height: 900,
    overflow: "hidden", border: "6px solid #facc15", boxSizing: "border-box",
  }}>
    <OffthreadVideo src={staticFile("capture.mp4")} style={{width: 1080, height: 900}} />
  </div>
);

const activeSegment = (frame: number) =>
  timing.segments.find((s) => frame >= s.start && frame < s.start + s.frames)
  ?? timing.segments[timing.segments.length - 1];

export const Episode: React.FC = () => {
  const frame = useCurrentFrame();
  const cur = activeSegment(frame);
  const talking = Math.floor(frame / 6) % 2 === 0;

  return (
    <AbsoluteFill style={{background: "#0d0d0d"}}>
      <Audio src={staticFile("voiceover.wav")} />

      <div style={{position: "absolute", top: 50, left: 180, width: 720}}>
        <Bill expr={cur.expression} pose={cur.pose} talking={talking} label={cur.label} />
      </div>

      {timing.segments.map((s, i) => (
        <Sequence key={i} from={s.start} durationInFrames={s.frames}>
          {s.visual === "capture" ? <CaptureVisual /> : <CardVisual text={s.text} />}
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
