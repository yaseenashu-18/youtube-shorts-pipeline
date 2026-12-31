import React from "react";
import { Composition } from "remotion";
import { ShortsCaptions, ShortsProps } from "./ShortsCaptions";

const defaultProps: ShortsProps = {
  videoSrc: "clip.mp4",
  hook: "Watch this",
  words: [
    { word: "Watch", start: 0.1, end: 0.45 },
    { word: "this", start: 0.45, end: 0.7 },
    { word: "closely", start: 0.7, end: 1.2 },
  ],
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="ShortsCaptions"
    component={ShortsCaptions}
    durationInFrames={30 * 60}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={defaultProps}
  />
);
