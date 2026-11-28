import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { TalkingHead } from "@met4citizen/talkinghead";
import { HeadAudio } from "@met4citizen/headaudio/modules/headaudio.mjs";
import workletUrl from "@met4citizen/headaudio/dist/headworklet.min.mjs?url";
import modelUrl from "@met4citizen/headaudio/dist/model-en-mixed.bin?url";

// Replace these sample GLBs with case-specific avatars using the same rig.
const PATIENT_MODELS: Record<string, { url: string; body: "M" | "F" }> = {
  stable_angina_01: { url: "/avatars/david.glb", body: "M" },
  migraine_01: { url: "/avatars/mpfb-optimized.glb", body: "F" },
  type2_diabetes_01: { url: "/avatars/julia.glb", body: "F" },
};

export interface PatientAvatarHandle { activateAudio: () => Promise<void> }
interface Props {
  caseId: string;
  trust: number;
  rapport: number;
  personaId: string;
  listening: boolean;
  audio: HTMLAudioElement | null;
}

/** TalkingHead renders the GLB; HeadAudio derives visemes from actual speech. */
const PatientAvatar = forwardRef<PatientAvatarHandle, Props>(function PatientAvatar({ caseId, trust, rapport, personaId, listening, audio }, ref) {
  const container = useRef<HTMLDivElement>(null);
  const headRef = useRef<TalkingHead | null>(null);
  const lipRef = useRef<HeadAudio | null>(null);
  const sources = useRef(new WeakMap<HTMLAudioElement, MediaElementAudioSourceNode>());
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [lipReady, setLipReady] = useState(false);
  const [lipUnavailable, setLipUnavailable] = useState(false);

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
          cameraView: "head", cameraRotateEnable: false, cameraZoomEnable: false,
          modelPixelRatio: 1, modelFPS: 30,
          lipsyncModules: [], lightAmbientIntensity: 2.2, lightDirectIntensity: 8,
          avatarIdleHeadMove: .2, avatarSpeakingHeadMove: .25,
        });
        headRef.current = head;
        const model = PATIENT_MODELS[caseId] ?? PATIENT_MODELS.stable_angina_01;
        await head.showAvatar({ ...model, avatarMood: "neutral", lipsyncLang: "en" }, null, () => {
          if (cancelled) throw new Error("Avatar load cancelled");
        });
        if (cancelled) return;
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

  useEffect(() => {
    const head = headRef.current;
    if (!head || status !== "ready") return;
    const guarded = trust < 40 || rapport < 35;
    head.setMood(!guarded && rapport > 65 ? "happy" : "neutral");
    head.setFixedValue("browDownLeft", guarded ? .15 : null, 600);
    head.setFixedValue("browDownRight", guarded ? .15 : null, 600);
    head.setFixedValue("browInnerUp", personaId === "anxious" || personaId === "embarrassed" ? .16 : null, 600);
    if (listening) head.lookAtCamera(1200);
  }, [trust, rapport, personaId, listening, status]);

  useEffect(() => {
    const head = headRef.current;
    const lip = lipRef.current;
    if (!audio || !head || !lip || !lipReady) return;
    let cancelled = false;
    let source: MediaElementAudioSourceNode | null = null;
    void (async () => {
      try {
        // Do not take over the element until the context can actually play.
        if (head.audioCtx.state !== "running") await head.audioCtx.resume();
        if (cancelled || head.audioCtx.state !== "running") return;
        source = sources.current.get(audio) ?? head.audioCtx.createMediaElementSource(audio);
        sources.current.set(audio, source);
        source.connect(head.audioCtx.destination);
        source.connect(lip);
      } catch (err) {
        console.warn("Audio-driven lip sync is unavailable", err);
      }
    })();
    return () => {
      cancelled = true;
      source?.disconnect();
    };
  }, [audio, lipReady]);

  return <div className="patient-portrait patient-3d" aria-label="Animated 3D patient avatar">
    <div className="patient-canvas" ref={container} />
    {status === "loading" && <div className="patient-loading">Preparing your patient…</div>}
    {status === "error" && <div className="patient-loading">3D patient unavailable</div>}
    {status === "ready" && lipUnavailable && <span className="patient-lip-warning">Lip sync unavailable</span>}
  </div>;
});

export default PatientAvatar;
