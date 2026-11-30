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

test('a pause after speech ends the turn while allowing a 1.6 second hesitation between clauses', () => {
  const pause = new RecordingPause(0);
  assert.deepEqual(sample(pause, quiet, 0, 400), []);
  assert.deepEqual(sample(pause, voice, 450, 650), []);
  assert.deepEqual(sample(pause, quiet, 700, 2250), []);
  assert.deepEqual(sample(pause, voice, 2300, 2500), []);
  assert.deepEqual(sample(pause, quiet, 2550, 4300), []);
  assert.equal(pause.observe(quiet, 4350), 'pause');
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
  assert.deepEqual(sample(pause, 0.003, 1350, 3100), []);
  assert.equal(pause.observe(0.003, 3150), 'pause');
});

test('a short spoken command still ends automatically', () => {
  const pause = new RecordingPause(0);
  assert.deepEqual(sample(pause, quiet, 0, 350), []);
  assert.deepEqual(sample(pause, voice, 400, 550), []);
  assert.deepEqual(sample(pause, quiet, 600, 2350), []);
  assert.equal(pause.observe(quiet, 2400), 'pause');
});
