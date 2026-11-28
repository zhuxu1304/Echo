import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { TalkingHead } from "@met4citizen/talkinghead";
import { HeadAudio } from "@met4citizen/headaudio/modules/headaudio.mjs";
import workletUrl from "@met4citizen/headaudio/dist/headworklet.min.mjs?url";
import modelUrl from "@met4citizen/headaudio/dist/model-en-mixed.bin?url";
import { gesturesWhileSpeaking, lookFor, reactionFor } from "../avatar/expression";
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

export interface PatientAvatarHandle { activateAudio: () => Promise<void> }
interface Props {
  caseId: string;
  /** Emotion after the turn on screen; null before the first answer. */
  emotion: PatientEmotion | null;
  /** Changes once per answer, so the one-shot reaction plays exactly once. */
  reactionKey: string | null;
  /** The patient has left: the avatar walks out of the room. */
  leaving: boolean;
  listening: boolean;
  audio: HTMLAudioElement | null;
}

/** TalkingHead renders the GLB; HeadAudio derives visemes from actual speech. */
const PatientAvatar = forwardRef<PatientAvatarHandle, Props>(function PatientAvatar({ caseId, emotion, reactionKey, leaving, listening, audio }, ref) {
  const container = useRef<HTMLDivElement>(null);
  const headRef = useRef<TalkingHead | null>(null);
  const lipRef = useRef<HeadAudio | null>(null);
  const sources = useRef(new WeakMap<HTMLAudioElement, MediaElementAudioSourceNode>());
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [lipReady, setLipReady] = useState(false);
  const [lipUnavailable, setLipUnavailable] = useState(false);
  const gestureChance = useRef(.5);
  gestureChance.current = gesturesWhileSpeaking(emotion);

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
        lip = new HeadAudio(head.audioCtx, { parameterData: { vadMode: 1 } });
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
    if (!head || status !== "ready" || !reactionKey) return;
    const reaction = reactionFor(emotion);
    if (!reaction) return;
    head.playGesture(reaction.face, reaction.seconds);
    if (!reaction.gesture) return;
    const later = setTimeout(() => head.playGesture(reaction.gesture as string, reaction.seconds), 450);
    return () => clearTimeout(later);
  }, [reactionKey, status]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (listening && status === "ready") headRef.current?.lookAtCamera(1200);
  }, [listening, status]);

  useEffect(() => {
    const head = headRef.current;
    const lip = lipRef.current;
    if (!audio || !head || !lip || !lipReady) return;
    let cancelled = false;
    let source: MediaElementAudioSourceNode | null = null;
    let hands: ReturnType<typeof setInterval> | undefined;
    void (async () => {
      try {
        // Do not take over the element until the context can actually play.
        if (head.audioCtx.state !== "running") await head.audioCtx.resume();
        if (cancelled || head.audioCtx.state !== "running") return;
        source = sources.current.get(audio) ?? head.audioCtx.createMediaElementSource(audio);
        sources.current.set(audio, source);
        source.connect(head.audioCtx.destination);
        source.connect(lip);
        // Each call is one movement; repeat while the patient talks.
        hands = setInterval(() => head.speakWithHands(0, gestureChance.current), 2600);
      } catch (err) {
        console.warn("Audio-driven lip sync is unavailable", err);
      }
    })();
    return () => {
      cancelled = true;
      clearInterval(hands);
      source?.disconnect();
    };
  }, [audio, lipReady]);

  const label = leaving ? "The patient has left the room" : `Animated 3D patient, seated across the desk, looking ${mood}`;
  return <div className={leaving ? "avatar-layer is-leaving" : `avatar-layer mood-${mood}`} role="img" aria-label={label}>
    <div className="avatar-canvas" ref={container} />
    {status === "loading" && <div className="avatar-loading">Preparing your patient…</div>}
    {status === "error" && <div className="avatar-loading">3D patient unavailable</div>}
    {status === "ready" && lipUnavailable && <span className="avatar-warning">Lip sync unavailable</span>}
  </div>;
});

export default PatientAvatar;
