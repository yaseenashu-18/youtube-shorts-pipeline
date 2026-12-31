import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type CaptionWord = {
  word: string;
  start: number; // seconds, clip-relative (whisperX JSON)
  end: number;
  speaker?: string | null;
};

export type ShortsProps = {
  videoSrc: string;
  hook?: string;
  words: CaptionWord[];
};

const groupWords = (words: CaptionWord[], size = 3): CaptionWord[][] => {
  const groups: CaptionWord[][] = [];
  for (let i = 0; i < words.length; i += size) groups.push(words.slice(i, i + size));
  return groups;
};

/** 1080x1920 karaoke captions synced to whisperX word timings. */
export const ShortsCaptions: React.FC<ShortsProps> = ({ videoSrc, hook, words }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const group = groupWords(words).find(
    (g) => time >= g[0].start - 0.05 && time <= g[g.length - 1].end + 0.12,
  );
  const hookOpacity = interpolate(time, [0, 0.15, 2.7, 3.1], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      <OffthreadVideo
        src={videoSrc}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
      {hook ? (
        <div
          style={{
            position: "absolute", top: 170, left: 70, right: 70, textAlign: "center",
            fontFamily: "Arial Black, Arial, sans-serif", fontSize: 72, lineHeight: 1.08,
            color: "#fff", textTransform: "uppercase", opacity: hookOpacity,
            textShadow: "0 6px 0 #000, 0 0 28px rgba(0,0,0,.65)",
          }}
        >
          {hook}
        </div>
      ) : null}
      {group ? (
        <div
          style={{
            position: "absolute", left: 60, right: 60, bottom: 430,
            display: "flex", justifyContent: "center", gap: 18, flexWrap: "wrap",
            fontFamily: "Arial Black, Arial, sans-serif", fontSize: 92,
            textTransform: "uppercase",
          }}
        >
          {group.map((word, i) => {
            const active = time >= word.start && time < word.end + 0.05;
            const pop = spring({
              frame: frame - Math.round(word.start * fps),
              fps,
              config: { damping: 14, stiffness: 260, mass: 0.6 },
            });
            return (
              <span
                key={`${word.start}-${i}`}
                style={{
                  color: active ? "#00e5ff" : "#fff",
                  transform: `scale(${active ? 1 + pop * 0.16 : 1})`,
                  textShadow: "0 7px 0 #000, 0 0 26px rgba(0,0,0,.7)",
                }}
              >
                {word.word}
              </span>
            );
          })}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
