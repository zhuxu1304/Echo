import type { PatientEmotion, PatientMood, PatientReaction } from "../types";

/** ARKit blend shapes held on top of TalkingHead's own mood animation (0..1 at full intensity). */
type Morphs = Partial<Record<string, number>>;

interface MoodLook {
  /** TalkingHead mood: changes idle animation, posture and baseline face. */
  head: "neutral" | "happy" | "angry" | "sad" | "fear";
  morphs: Morphs;
}

// Clearly readable across the desk, tuned for the realistic Avaturn faces:
// TalkingHead couples browDown to the upper eyelids, so strong brow/squint
// values make the patient look sleepy. Tension is shown with the mouth
// (press, frown, jaw) and sneer instead, keeping the eyes open.
const MOOD_LOOK: Record<PatientMood, MoodLook> = {
  warm: { head: "happy", morphs: { mouthSmileLeft: .4, mouthSmileRight: .4, cheekSquintLeft: .25, cheekSquintRight: .25, browInnerUp: .1 } },
  neutral: { head: "neutral", morphs: {} },
  uneasy: { head: "fear", morphs: { browInnerUp: .6, eyeWideLeft: .2, eyeWideRight: .2, mouthFrownLeft: .15, mouthFrownRight: .15, mouthStretchLeft: .15, mouthStretchRight: .15 } },
  guarded: { head: "neutral", morphs: { browDownLeft: .28, browDownRight: .28, eyeSquintLeft: .12, eyeSquintRight: .12, mouthPressLeft: .3, mouthPressRight: .3, mouthFrownLeft: .2, mouthFrownRight: .2 } },
  irritated: { head: "angry", morphs: { browDownLeft: .5, browDownRight: .5, noseSneerLeft: .35, noseSneerRight: .35, eyeSquintLeft: .18, eyeSquintRight: .18, mouthFrownLeft: .4, mouthFrownRight: .4, mouthPressLeft: .3, mouthPressRight: .3, jawForward: .15 } },
  hurt: { head: "sad", morphs: { browInnerUp: .8, mouthFrownLeft: .55, mouthFrownRight: .55, mouthRollLower: .15, eyesLookDown: .2 } },
  leaving: { head: "angry", morphs: { browDownLeft: .62, browDownRight: .62, noseSneerLeft: .45, noseSneerRight: .45, eyeSquintLeft: .22, eyeSquintRight: .22, mouthFrownLeft: .5, mouthFrownRight: .5, mouthPressLeft: .35, mouthPressRight: .35, jawForward: .2 } },
};

/** Every morph any mood may hold, so switching moods releases the previous ones. */
export const MOOD_MORPHS: readonly string[] = [...new Set(Object.values(MOOD_LOOK).flatMap((look) => Object.keys(look.morphs)))];

export interface Look {
  head: MoodLook["head"];
  morphs: Record<string, number | null>;
}

export function lookFor(emotion: PatientEmotion | null): Look {
  const mood = emotion?.mood ?? "neutral";
  const strength = Math.max(.6, Math.min(1, emotion?.intensity ?? .5) * 1.25);
  const target = MOOD_LOOK[mood].morphs;
  const morphs = Object.fromEntries(MOOD_MORPHS.map((name) => {
    const value = target[name];
    return [name, value === undefined ? null : Math.min(1, value * strength)];
  }));
  return { head: MOOD_LOOK[mood].head, morphs };
}

/** One-shot reaction: an animated facial expression, then an optional hand/head gesture. */
export interface Reaction { face: string; gesture: string | null; seconds: number }

const REACTIONS: Record<PatientReaction, Reaction> = {
  pleased: { face: "😊", gesture: "yes", seconds: 2.5 },
  relieved: { face: "🥺", gesture: "yes", seconds: 3 },
  confused: { face: "🤔", gesture: "shrug", seconds: 3 },
  annoyed: { face: "🙄", gesture: "side", seconds: 3 },
  offended: { face: "😠", gesture: "no", seconds: 3 },
  puzzled: { face: "😳", gesture: "shrug", seconds: 2.5 },
};

export function reactionFor(emotion: PatientEmotion | null): Reaction | null {
  if (!emotion) return null;
  if (emotion.mood === "leaving") return { face: "😡", gesture: "handup", seconds: 4 };
  return emotion.reaction ? REACTIONS[emotion.reaction] : null;
}

/** Talking hands only when the patient is engaged or agitated, not when withdrawn. */
export function gesturesWhileSpeaking(emotion: PatientEmotion | null): number {
  const mood = emotion?.mood ?? "neutral";
  if (mood === "hurt" || mood === "uneasy" || mood === "guarded") return .2;
  if (mood === "irritated" || mood === "leaving" || mood === "warm") return .8;
  return .5;
}
