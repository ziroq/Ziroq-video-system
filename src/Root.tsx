import React from "react";
import {Composition} from "remotion";
import {Episode} from "./Episode";
import {timing} from "./timing";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Episode"
    component={Episode}
    durationInFrames={Math.max(30, timing.totalFrames)}
    fps={timing.fps}
    width={1080}
    height={1920}
  />
);
