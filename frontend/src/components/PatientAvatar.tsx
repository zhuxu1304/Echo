import { forwardRef, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { TalkingHead } from "@met4citizen/talkinghead";
import { HeadAudio } from "@met4citizen/headaudio/modules/headaudio.mjs";
import workletUrl from "@met4citizen/headaudio/dist/headworklet.min.mjs?url";
import modelUrl from "@met4citizen/headaudio/dist/model-en-mixed.bin?url";
import { schedulePatientActivity, type PatientActivity } from "../avatar/activity";
import { lookFor, reactionFor } from "../avatar/expression";
import { applySeatedPoses, frameSeated } from "../avatar/framing";
import type { PatientEmotion } from "../types";

// Case-specific Avaturn avatars (Mixamo rig, ARKit blend shapes + Oculus visemes).
const PATIENT_MODELS: Record<string, { url: string; body: "M" | "F" }> = {
  stable_angina_01: { url: "/avatars/peter.glb", body: "M" },
  migraine_01: { url: "/avatars/sophie.glb", body: "F" },
  type2_diabetes_01: { url: "/avatars/angela.glb", body: "F" },
};

/**
 * Lights matched to the room photo: soft daylight fill, a gentle key from the
 * front-left (room light) and a bright rim from behind-right (the window).
 * Spherical angles: phi from straight up, theta around the vertical axis from the camera.
 */
const ROOM_LIGHTING = {
  lightAmbientColor: 0xfff6ee, lightAmbientIntensity: 1.55,
  lightDirectColor: 0xfff0e2, lightDirectIntensity: 3, lightDirectPhi: 1.05, lightDirectTheta: -0.5,
  lightSpotColor: 0xfff8ee, lightSpotIntensity: 14, lightSpotPhi: 0.75, lightSpotTheta: 2.5, lightSpotDispersion: 1,
};
const REACTION_GESTURE_CUE_SECONDS = .45;
const REACTION_GESTURE_LATEST_SECONDS = 1.2;
const GESTURE_TRANSITION_MS = 240;

export interface PatientAvatarHandle { activateAudio: () => Promise<void> }
interface Props {
  caseId: string;
  /** Emotion after the turn on screen; null before the first answer. */
  emotion: PatientEmotion | null;
  /** Changes once per answer, so the one-shot reaction plays exactly once. */
  reactionKey: string | null;
  /** The patient has left: the avatar walks out of the room. */
  leaving: boolean;
  activity: PatientActivity | null;
  audio: HTMLAudioElement | null;
  speechSource: HTMLAudioElement | null;
}

/** TalkingHead renders the GLB; HeadAudio derives visemes from actual speech. */
const PatientAvatar = forwardRef<PatientAvatarHandle, Props>(function PatientAvatar({ caseId, emotion, reactionKey, leaving, activity, audio, speechSource }, ref) {
  const container = useRef<HTMLDivElement>(null);
  const headRef = useRef<TalkingHead | null>(null);
  const lipRef = useRef<HeadAudio | null>(null);
  const sources = useRef(new WeakMap<HTMLAudioElement, MediaElementAudioSourceNode>());
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [lipReady, setLipReady] = useState(false);
  const [lipUnavailable, setLipUnavailable] = useState(false);
  const reactedTurns = useRef(new Set<string>());

  useImperativeHandle(ref, () => ({
    async activateAudio() {
      const ctx = headRef.current?.audioCtx;
      if (ctx && ctx.state === "suspended") await ctx.resume();
    },
  }), []);

  useEffect(() => {
    const node = container.current;
    if (!node) return;
    let cancelled = false;
    let head: TalkingHead | null = null;
    let lip: HeadAudio | null = null;
    let avatarLoaded = false;
    reactedTurns.current.clear();
    setStatus("loading");
    setLipReady(false);
    setLipUnavailable(false);
    sources.current = new WeakMap();
    const initialization = (async () => {
      try {
        head = new TalkingHead(node, {
          // "upper" base view; frameSeated() then aims it per avatar (desk ≈ 33 cm below the shoulders).
          cameraView: "upper", cameraRotateEnable: false, cameraZoomEnable: false,
          modelPixelRatio: 1, modelFPS: 30,
          lipsyncModules: [], ...ROOM_LIGHTING,
          // The media element has its own dry output. Use the head's speech mixer for analysis only.
          mixerGainSpeech: 0,
          avatarIdleHeadMove: .2, avatarSpeakingHeadMove: .25,
          // A patient across the desk mostly looks at the doctor (the camera).
          avatarIdleEyeContact: .6, avatarSpeakingEyeContact: .75,
        });
        headRef.current = head;
        applySeatedPoses(head);
        const model = PATIENT_MODELS[caseId] ?? PATIENT_MODELS.stable_angina_01;
        await head.showAvatar({ ...model, avatarMood: "neutral", lipsyncLang: "en" }, null, () => {
          if (cancelled) throw new Error("Avatar load cancelled");
        });
        if (cancelled) return;
        frameSeated(head);
        avatarLoaded = true;
        setStatus("ready");
        if (!head.audioCtx.audioWorklet) { setLipUnavailable(true); return; }
        await head.audioCtx.audioWorklet.addModule(workletUrl);
        if (cancelled) return;
        lip = new HeadAudio(head.audioCtx, { visemeMinMs: 80, visemeRampMs: 65, parameterData: { vadMode: 1 } });
        await lip.loadModel(modelUrl);
        if (cancelled) { lip.disconnect(); return; }
        const liveHead = head;
        lip.onvalue = (name, value) => {
          const target = liveHead.mtAvatar[name];
          if (target) Object.assign(target, { newvalue: value, needsUpdate: true });
        };
        const liveLip = lip;
        head.opt.update = (dt) => liveLip.update(dt);
        lipRef.current = lip;
        setLipReady(true);
      } catch (err) {
        if (!cancelled) {
          console.error("Unable to initialize patient avatar", err);
          if (!avatarLoaded) setStatus("error");
          else setLipUnavailable(true);
        }
      }
    })();
    return () => {
      cancelled = true;
      lipRef.current = null;
      headRef.current = null;
      lip?.disconnect();
      if (head) {
        const ctx = head.audioCtx;
        head.dispose();
        // A loader still in flight may call TalkingHead.stop(); leave the
        // context open until it settles to avoid suspending a closed context.
        void initialization.finally(() => { if (ctx.state !== "closed") void ctx.close(); });
      }
    };
  }, [caseId]);

  const mood = emotion?.mood ?? "neutral";
  const intensity = emotion?.intensity ?? .5;
  useEffect(() => {
    const head = headRef.current;
    if (!head || status !== "ready") return;
    const look = lookFor(emotion);
    head.setMood(look.head);
    Object.entries(look.morphs).forEach(([name, value]) => head.setFixedValue(name, value, 700));
  }, [mood, intensity, status]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const head = headRef.current;
    if (!head || status !== "ready" || !reactionKey || reactedTurns.current.has(reactionKey)) return;
    reactedTurns.current.add(reactionKey);
    const reaction = reactionFor(emotion);
    if (!reaction) return;
    const { face, gesture, seconds } = reaction;

    if (!audio) {
      head.playGesture(face, Math.min(seconds, 1.5));
      const later = gesture ? setTimeout(() => {
        head.playGesture(gesture, 1, false, GESTURE_TRANSITION_MS);
      }, REACTION_GESTURE_CUE_SECONDS * 1000) : undefined;
      return () => {
        clearTimeout(later);
        head.stopGesture(GESTURE_TRANSITION_MS);
      };
    }

    // If the avatar loaded late or the listener sought ahead, skip the opening reaction.
    if (audio.paused || audio.ended || audio.currentTime > REACTION_GESTURE_CUE_SECONDS) return;
    const remaining = () => Number.isFinite(audio.duration) ? audio.duration - audio.currentTime : seconds;
    head.playGesture(face, Math.max(.3, Math.min(seconds, 1.5, remaining())));
    const stop = () => {
      head.stopGesture(GESTURE_TRANSITION_MS);
      audio.removeEventListener("timeupdate", cueGesture);
    };
    const cueGesture = () => {
      if (!gesture || audio.paused || audio.ended || audio.seeking || audio.currentTime < REACTION_GESTURE_CUE_SECONDS) return;
      audio.removeEventListener("timeupdate", cueGesture);
      if (audio.currentTime <= REACTION_GESTURE_LATEST_SECONDS && remaining() > .4) {
        head.playGesture(gesture, Math.min(1, remaining() - .2), false, GESTURE_TRANSITION_MS);
      }
    };
    audio.addEventListener("timeupdate", cueGesture);
    audio.addEventListener("ended", stop);
    audio.addEventListener("pause", stop);
    return () => {
      audio.removeEventListener("ended", stop);
      audio.removeEventListener("pause", stop);
      stop();
    };
  }, [audio, emotion, reactionKey, status]);

  useEffect(() => {
    const head = headRef.current;
    if (!head || status !== "ready" || !activity || audio || leaving) return;
    return schedulePatientActivity(head, activity);
  }, [activity, audio, leaving, status]);

  useLayoutEffect(() => {
    const head = headRef.current;
    const lip = lipRef.current;
    if (!speechSource || !head || !lip || !lipReady) return;
    let cancelled = false;
    let source: MediaElementAudioSourceNode | null = null;
    void (async () => {
      try {
        // Do not take over the element until the context can actually play.
        if (head.audioCtx.state !== "running") await head.audioCtx.resume();
        if (cancelled || head.audioCtx.state !== "running") return;
        source = sources.current.get(speechSource) ?? head.audioCtx.createMediaElementSource(speechSource);
        sources.current.set(speechSource, source);
        source.connect(head.audioCtx.destination);
        source.connect(head.audioAnalyzerNode);
        source.connect(lip);
      } catch (err) {
        console.warn("Audio-driven lip sync is unavailable", err);
      }
    })();
    return () => {
      cancelled = true;
      source?.disconnect();
    };
  }, [speechSource, lipReady]);

  useEffect(() => {
    const head = headRef.current;
    if (!head || !audio || status !== "ready") return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      const speaking = !motion.matches && !audio.paused && !audio.ended && !audio.seeking;
      if (speaking && !head.isSpeaking) head.makeEyeContact(600);
      head.isSpeaking = speaking;
      head.stateName = speaking ? "speaking" : "idle";
    };
    const rest = () => { head.isSpeaking = false; head.stateName = "idle"; };
    sync();
    audio.addEventListener("playing", sync);
    audio.addEventListener("waiting", rest);
    audio.addEventListener("seeking", rest);
    audio.addEventListener("pause", rest);
    audio.addEventListener("ended", rest);
    motion.addEventListener("change", sync);
    return () => {
      audio.removeEventListener("playing", sync);
      audio.removeEventListener("waiting", rest);
      audio.removeEventListener("seeking", rest);
      audio.removeEventListener("pause", rest);
      audio.removeEventListener("ended", rest);
      motion.removeEventListener("change", sync);
      rest();
    };
  }, [audio, status]);

  const label = leaving ? "The patient has left the room" : `Animated 3D patient, seated across the desk, looking ${mood}`;
  return <div className={leaving ? "avatar-layer is-leaving" : `avatar-layer mood-${mood}`} role="img" aria-label={label}>
    <div className="avatar-canvas" ref={container} />
    {status === "loading" && <div className="avatar-loading">Preparing your patient…</div>}
    {status === "error" && <div className="avatar-loading">3D patient unavailable</div>}
    {status === "ready" && lipUnavailable && <span className="avatar-warning">Lip sync unavailable</span>}
  </div>;
});

export default PatientAvatar;
