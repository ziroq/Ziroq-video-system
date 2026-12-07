import React from "react";
import {
  AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, spring,
  staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import {timing} from "./timing";

type Seg = (typeof timing.segments)[number];

const activeSegment = (frame: number): Seg =>
  timing.segments.find((s) => frame >= s.start && frame < s.start + s.frames)
  ?? timing.segments[timing.segments.length - 1];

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
        fontSize: 150, fontWeight: 900, color: "#facc15", textAlign: "center",
        lineHeight: 1.05, padding: "0 40px",
        transform: `scale(${0.5 + 0.5 * s})`,
        textShadow: "6px 6px 0 #000",
      }}>{text}</div>
    </div>
  );
};

const CaptureVisual: React.FC<{total: number}> = ({total}) => {
  const local = useCurrentFrame();
  const zoom = interpolate(local, [0, total], [1.2, 1.0], {extrapolateRight: "clamp"});
  return (
    <div style={{
      position: "absolute", top: 920, left: 0, width: 1080, height: 900,
      overflow: "hidden", border: "6px solid #facc15", boxSizing: "border-box",
    }}>
      <OffthreadVideo
        src={staticFile("capture.mp4")}
        style={{width: 1080, height: 900, transform: `scale(${zoom})`, transformOrigin: "50% 40%"}}
      />
    </div>
  );
};

const BillLayer: React.FC<{seg: Seg}> = ({seg}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const local = frame - seg.start;
  const enter = spring({frame: local, fps, config: {damping: 12, stiffness: 140}});
  const isCapture = seg.visual === "capture";

  const x = isCapture
    ? interpolate(enter, [0, 1], [0, 250])
    : interpolate(enter, [0, 1], [-420, 0]);
  const y = isCapture ? interpolate(enter, [0, 1], [0, 520]) : 0;
  const s = isCapture ? interpolate(enter, [0, 1], [1, 0.5]) : 1;
  const shake = local < 8 ? Math.sin(local * 2.5) * (8 - local) * 2 : 0;
  const bob = Math.sin(frame / 9) * 6;
  const push = interpolate(local, [0, seg.frames], [1, 1.06], {extrapolateRight: "clamp"});

  return (
    <div style={{
      position: "absolute", top: 80, left: 0, width: 1080, height: 800,
      display: "flex", justifyContent: "center", alignItems: "center", pointerEvents: "none",
    }}>
      <Img
        src={staticFile("bill3d.png")}
        style={{
          height: 760,
          transform: `translate(${x + shake}px, ${y + bob}px) scale(${s * push})`,
        }}
      />
    </div>
  );
};

export const Episode: React.FC = () => {
  const frame = useCurrentFrame();
  const cur = activeSegment(frame);
  return (
    <AbsoluteFill style={{background: "#0d0d0d"}}>
      <Audio src={staticFile("voiceover.wav")} />
      {timing.segments.map((s, i) => (
        <Sequence key={i} from={s.start} durationInFrames={s.frames}>
          {s.visual === "capture"
            ? <CaptureVisual total={s.frames} />
            : <CardVisual text={s.text} />}
        </Sequence>
      ))}
      <BillLayer seg={cur} />
      <div style={{
        position: "absolute", top: 40, left: 0, width: 1080, textAlign: "center",
        fontSize: 56, fontWeight: 900, color: "#ffffff", textShadow: "4px 4px 0 #000",
      }}>{cur.label}</div>
    </AbsoluteFill>
  );
};
