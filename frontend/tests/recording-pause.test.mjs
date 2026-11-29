import test from 'node:test';
import assert from 'node:assert/strict';
import { RecordingPause } from '../src/recordingPause.ts';

const quiet = 0.001;
const voice = 0.055;

function sample(pause, level, from, through) {
  const events = [];
  for (let time = from; time <= through; time += 50) {
    const event = pause.observe(level, time);
    if (event) events.push(event);
  }
  return events;
}

test('a pause after speech ends the turn without ending on a brief hesitation', () => {
  const pause = new RecordingPause(0);
  assert.deepEqual(sample(pause, quiet, 0, 400), []);
  assert.deepEqual(sample(pause, voice, 450, 650), []);
  assert.deepEqual(sample(pause, quiet, 700, 1700), []);
  assert.deepEqual(sample(pause, voice, 1750, 1950), []);
  assert.deepEqual(sample(pause, quiet, 2000, 3350), []);
  assert.equal(pause.observe(quiet, 3400), 'pause');
});

test('silence and a microphone pop do not create an utterance', () => {
  const pause = new RecordingPause(0);
  assert.deepEqual(sample(pause, quiet, 0, 500), []);
  assert.equal(pause.observe(0.2, 550), undefined);
  assert.deepEqual(sample(pause, quiet, 600, 9950), []);
  assert.equal(pause.observe(quiet, 10000), 'no-speech');
});

test('quiet speech can end automatically without confusing background noise for speech', () => {
  const pause = new RecordingPause(0);
  assert.deepEqual(sample(pause, 0.003, 0, 1100), []);
  assert.deepEqual(sample(pause, 0.014, 1150, 1300), []);
  assert.deepEqual(sample(pause, 0.003, 1350, 2700), []);
  assert.equal(pause.observe(0.003, 2750), 'pause');
});
