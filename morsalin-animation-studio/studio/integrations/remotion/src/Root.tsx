import React from 'react';
import {Composition, CalculateMetadataFunction} from 'remotion';
import {TitleCard, LowerThird, LessonCard, GraphicProps} from './Graphics';

const defaults: GraphicProps = {
  text: 'Tara and the Rolling Mangoes',
  sub: '',
  lang: 'en',
  accent: '#FFD600',
  width: 1080,
  height: 1920,
  fps: 30,
  seconds: 3,
  seed: 1,
};

// Size, frame rate and length come from the props, so Python can ask for any resolution (1080p or 4K).
const meta: CalculateMetadataFunction<GraphicProps> = ({props}) => ({
  width: props.width,
  height: props.height,
  fps: props.fps,
  durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
});

export const Root: React.FC = () => (
  <>
    <Composition id="TitleCard" component={TitleCard} defaultProps={defaults} calculateMetadata={meta}
      width={1080} height={1920} fps={30} durationInFrames={90} />
    <Composition id="LowerThird" component={LowerThird} defaultProps={{...defaults, text: 'Tara', sub: 'the kind girl', seconds: 2.5}}
      calculateMetadata={meta} width={1080} height={1920} fps={30} durationInFrames={75} />
    <Composition id="LessonCard" component={LessonCard} defaultProps={{...defaults, text: 'Helping others makes every day brighter.', sub: 'Lesson', seconds: 3}}
      calculateMetadata={meta} width={1080} height={1920} fps={30} durationInFrames={90} />
  </>
);
