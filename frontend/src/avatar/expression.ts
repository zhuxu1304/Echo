import type { PatientEmotion, PatientMood, PatientReaction } from "../types";

/** ARKit blend shapes held on top of TalkingHead's own mood animation (0..1 at full intensity). */
type Morphs = Partial<Record<string, number>>;

interface MoodLook {
  /** TalkingHead mood: changes idle animation, posture and baseline face. */
  head: "neutral" | "happy" | "angry" | "sad" | "fear";
  morphs: Morphs;
}

// Deliberately exaggerated so the state is readable at a glance across the desk.
const MOOD_LOOK: Record<PatientMood, MoodLook> = {
  warm: { head: "happy", morphs: { mouthSmileLeft: .45, mouthSmileRight: .45, cheekSquintLeft: .3, cheekSquintRight: .3 } },
  neutral: { head: "neutral", morphs: {} },
  uneasy: { head: "fear", morphs: { browInnerUp: .65, eyeWideLeft: .25, eyeWideRight: .25, mouthFrownLeft: .2, mouthFrownRight: .2 } },
  guarded: { head: "neutral", morphs: { browDownLeft: .45, browDownRight: .45, eyeSquintLeft: .3, eyeSquintRight: .3, mouthFrownLeft: .25, mouthFrownRight: .25 } },
  irritated: { head: "angry", morphs: { browDownLeft: .8, browDownRight: .8, noseSneerLeft: .45, noseSneerRight: .45, eyeSquintLeft: .4, eyeSquintRight: .4, mouthFrownLeft: .45, mouthFrownRight: .45 } },
  hurt: { head: "sad", morphs: { browInnerUp: .85, mouthFrownLeft: .6, mouthFrownRight: .6, eyesLookDown: .3 } },
  leaving: { head: "angry", morphs: { browDownLeft: 1, browDownRight: 1, noseSneerLeft: .6, noseSneerRight: .6, eyeSquintLeft: .45, eyeSquintRight: .45, mouthFrownLeft: .6, mouthFrownRight: .6 } },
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
