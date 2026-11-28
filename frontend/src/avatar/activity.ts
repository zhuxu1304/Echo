import type { AnimationTemplate, TalkingHead } from "@met4citizen/talkinghead";

export type PatientActivity = "idle" | "listening" | "thinking" | "preparing";

const glanceAtDesk: AnimationTemplate = {
  name: "patient-desk-glance", delay: 4700, dt: [480, 750, 600],
  vs: { headRotateX: [.07, .07, 0], eyesRotateX: [.24, .24, 0], headMove: [0], eyeContact: [false] },
};

const glanceAside: AnimationTemplate = {
  name: "patient-look-aside", delay: 5800, dt: [520, 900, 650],
  vs: { headRotateY: [.085, .085, 0], eyesRotateY: [.24, .24, 0], headMove: [0], eyeContact: [false] },
};

const activityCues: Record<PatientActivity, AnimationTemplate[]> = {
  idle: [
    { ...glanceAtDesk, delay: 8000 },
    { ...glanceAside, delay: 18400 },
  ],
  listening: [
    {
      name: "patient-listening", delay: 820, dt: [400, 420, 520],
      vs: { headRotateZ: [-.055, -.035, 0], headRotateX: [.027, .015, 0], headMove: [0], eyeContact: [true] },
    },
  ],
  thinking: [
    {
      name: "patient-thinking", delay: 500, dt: [420, 730, 500],
      vs: {
        headRotateY: [-.075, -.075, 0], headRotateZ: [.04, .04, 0],
        eyesRotateY: [-.2, -.2, 0], eyesRotateX: [-.09, -.09, 0], headMove: [0], eyeContact: [false],
      },
    },
    glanceAtDesk,
  ],
  preparing: [
    {
      name: "patient-preparing-to-answer", delay: 850, dt: [530, 180, 750],
      vs: { chestInhale: [.34, .34, 0], headRotateX: [-.038, -.038, 0], headMove: [0], eyeContact: [true] },
    },
    glanceAside,
  ],
};

/** Add finite, posture-safe cues to TalkingHead's own animation clock. */
export function schedulePatientActivity(head: TalkingHead, activity: PatientActivity): () => void {
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let queued: ReturnType<TalkingHead["animFactory"]>[] = [];

  const clear = () => {
    for (const animation of queued) {
      const index = head.animQueue.indexOf(animation);
      if (index !== -1) head.animQueue.splice(index, 1);
    }
    queued = [];
  };

  const schedule = () => {
    clear();
    if (motion.matches) return;
    queued = activityCues[activity].map((cue) => head.animFactory(cue));
    head.animQueue.push(...queued);
  };

  schedule();
  motion.addEventListener("change", schedule);
  return () => {
    motion.removeEventListener("change", schedule);
    clear();
  };
}
