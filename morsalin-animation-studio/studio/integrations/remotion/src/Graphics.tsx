import React from 'react';
import {AbsoluteFill, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig, random} from 'remotion';

export type GraphicProps = {
  text: string;
  sub: string;
  lang: 'en' | 'bn';
  accent: string;
  width: number;
  height: number;
  fps: number;
  seconds: number;
  seed: number;
};

// Fonts come from the studio's assets/fonts folder (passed as --public-dir). Hind Siliguri renders Bangla correctly.
const FontFaces: React.FC = () => (
  <style>{`
    @font-face { font-family: 'Outfit'; src: url('${staticFile('Outfit-Bold.ttf')}'); font-weight: 700; }
    @font-face { font-family: 'Hind Siliguri'; src: url('${staticFile('HindSiliguri-Bold.ttf')}'); font-weight: 700; }
  `}</style>
);

const family = (lang: string) => (lang === 'bn' ? "'Hind Siliguri'" : "'Outfit'");
const outline = (px: number) =>
  [`${px}px 0 0 #000`, `-${px}px 0 0 #000`, `0 ${px}px 0 #000`, `0 -${px}px 0 #000`, `0 ${px * 1.6}px ${px * 2}px rgba(0,0,0,.45)`].join(',');

// Fade in and out at the ends of every graphic.
const useLife = () => {
  const f = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  const out = interpolate(f, [durationInFrames - fps * 0.4, durationInFrames - 1], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return {f, fps, durationInFrames, out};
};

// Big title: each word drops in on its own spring, with a slightly different angle per word (hand-made feel).
export const TitleCard: React.FC<GraphicProps> = ({text, sub, lang, accent, width, seed}) => {
  const {f, fps, out} = useLife();
  // a one-letter word ("A") stays with the next word, so it never hangs at the end of a line
  const words = text.split(/\s+/).filter(Boolean).reduce((acc: string[], w) => {
    const prev = acc[acc.length - 1];
    if (prev !== undefined && prev.length === 1 && /[A-Za-z]/.test(prev)) acc[acc.length - 1] = prev + '\u00a0' + w;
    else acc.push(w);
    return acc;
  }, []);
  const size = width * (words.length > 5 ? 0.085 : 0.1);
  return (
    <AbsoluteFill style={{justifyContent: 'flex-start', alignItems: 'center', paddingTop: width * 0.32, opacity: out}}>
      <FontFaces />
      <div style={{width: width * 0.86, textAlign: 'center', lineHeight: 1.15, textWrap: 'balance'}}>
        {words.map((w, i) => {
          const s = spring({frame: f - i * 3, fps, config: {damping: 11, mass: 0.6}});
          const rot = (random(`${seed}-${i}`) - 0.5) * 8 * (1 - s) ;
          return (
            <span key={i} style={{display: 'inline-block', margin: `0 ${size * 0.14}px`, fontFamily: family(lang), fontWeight: 700,
              fontSize: size, color: accent, textShadow: outline(size * 0.07),
              transform: `translateY(${(1 - s) * -size * 1.4}px) rotate(${rot}deg) scale(${0.6 + 0.4 * s})`, opacity: Math.min(1, s * 1.5)}}>
              {w}
            </span>
          );
        })}
      </div>
      {sub ? (
        <div style={{marginTop: size * 0.4, fontFamily: family(lang), fontWeight: 700, fontSize: size * 0.42, color: '#fff',
          textShadow: outline(size * 0.035), opacity: interpolate(f, [fps * 0.5, fps * 0.9], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
          {sub}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

// Name label that slides in from the left, near the top (the lower part of a 9:16 frame is kept for subtitles).
export const LowerThird: React.FC<GraphicProps> = ({text, sub, lang, accent, width, height}) => {
  const {f, fps, out} = useLife();
  const s = spring({frame: f, fps, config: {damping: 14}});
  const bar = spring({frame: f - 4, fps, config: {damping: 16}});
  const size = width * 0.07;
  return (
    <AbsoluteFill style={{opacity: out}}>
      <FontFaces />
      <div style={{position: 'absolute', left: width * 0.07, top: height * 0.12, transform: `translateX(${(1 - s) * -width * 0.6}px)`}}>
        <div style={{background: accent, height: size * 0.12, width: size * 4 * bar, borderRadius: size * 0.06, marginBottom: size * 0.15}} />
        <div style={{fontFamily: family(lang), fontWeight: 700, fontSize: size, color: '#fff', textShadow: outline(size * 0.06)}}>{text}</div>
        {sub ? <div style={{fontFamily: family(lang), fontWeight: 700, fontSize: size * 0.5, color: accent, textShadow: outline(size * 0.035)}}>{sub}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

// Moral of the story on a rounded card that pops up from the bottom.
export const LessonCard: React.FC<GraphicProps> = ({text, sub, lang, accent, width, height}) => {
  const {f, fps, out} = useLife();
  const s = spring({frame: f, fps, config: {damping: 12, mass: 0.7}});
  const size = width * 0.062;
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', opacity: out}}>
      <FontFaces />
      <div style={{transform: `translateY(${(1 - s) * height * 0.3}px) scale(${0.85 + 0.15 * s})`, background: 'rgba(12,16,40,0.78)',
        border: `${size * 0.1}px solid ${accent}`, borderRadius: size * 0.8, padding: `${size * 0.7}px ${size * 0.9}px`, width: width * 0.78,
        textAlign: 'center'}}>
        {sub ? <div style={{fontFamily: family(lang), fontWeight: 700, fontSize: size * 0.6, color: accent, marginBottom: size * 0.3}}>{sub}</div> : null}
        <div style={{fontFamily: family(lang), fontWeight: 700, fontSize: size, lineHeight: 1.25, color: '#fff', textShadow: outline(size * 0.05)}}>{text}</div>
      </div>
    </AbsoluteFill>
  );
};
