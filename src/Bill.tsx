import React from "react";
import {useCurrentFrame} from "remotion";

type Props = {expr: string; pose: string; talking: boolean; label: string};

const INK = "#111";
const PAPER = "#f7f3e8";

// Receipt body with a torn zigzag bottom edge.
const bodyPoints = (() => {
  const pts = ["30,20", "330,20", "330,330"];
  const n = 14;
  for (let i = n; i >= 0; i--) {
    const x = 30 + (300 * i) / n;
    pts.push(`${x},${i % 2 === 0 ? 352 : 330}`);
  }
  return pts.join(" ");
})();

// Arm endpoints for each pose. Shoulders are at (30,200) and (330,200).
const ARMS: Record<string, [[number, number], [number, number]]> = {
  point:     [[30, 240], [420, 120]],
  hold_card: [[30, 250], [330, 250]],
  shrug:     [[-10, 150], [370, 150]],
  hands_up:  [[-20, 30], [380, 30]],
};

const BROWS: Record<string, [string, string]> = {
  neutral:    ["M100 96 L150 96", "M210 96 L260 96"],
  suspicious: ["M100 110 L150 88", "M210 88 L260 104"],
  shocked:    ["M100 72 L150 72", "M210 72 L260 72"],
  smug:       ["M100 98 L150 98", "M210 104 L260 90"],
  sad:        ["M100 86 L150 102", "M210 102 L260 86"],
};

const mouth = (expr: string, talking: boolean) => {
  if (talking) {
    return (
      <ellipse cx={180} cy={200} rx={34}
        ry={expr === "shocked" ? 26 : 16} fill={INK} />
    );
  }
  const d =
    expr === "sad" ? "M140 214 Q180 190 220 214" :
    expr === "shocked" ? "M150 200 L210 200" :
    "M140 198 Q180 218 220 198";
  return <path d={d} stroke={INK} strokeWidth={8} fill="none" strokeLinecap="round" />;
};

export const Bill: React.FC<Props> = ({expr, pose, talking, label}) => {
  const frame = useCurrentFrame();
  const bob = Math.sin(frame / 9) * 6;
  const [leftHand, rightHand] = ARMS[pose] ?? ARMS.point;
  const [browL, browR] = BROWS[expr] ?? BROWS.neutral;
  const eyeR = expr === "shocked" ? 26 : 20;

  return (
    <svg viewBox="-40 0 440 420" width="100%" style={{overflow: "visible"}}>
      <g transform={`translate(0 ${bob})`}>
        <line x1={30} y1={200} x2={leftHand[0]} y2={leftHand[1]}
          stroke={INK} strokeWidth={22} strokeLinecap="round" />
        <line x1={330} y1={200} x2={rightHand[0]} y2={rightHand[1]}
          stroke={INK} strokeWidth={22} strokeLinecap="round" />
        <polygon points={bodyPoints} fill={PAPER} stroke={INK}
          strokeWidth={6} strokeLinejoin="round" />
        <text x={180} y={290} textAnchor="middle" fontSize={34} fontWeight={700}
          fontFamily="Courier New, monospace" fill={INK}>{label}</text>
        <path d={browL} stroke={INK} strokeWidth={10} strokeLinecap="round" />
        <path d={browR} stroke={INK} strokeWidth={10} strokeLinecap="round" />
        <circle cx={125} cy={140} r={eyeR} fill={INK} />
        <circle cx={235} cy={140} r={eyeR} fill={INK} />
        {mouth(expr, talking)}
      </g>
    </svg>
  );
};
