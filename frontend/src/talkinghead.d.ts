declare module "@met4citizen/talkinghead" {
  interface Vector3Like { x: number; y: number; z: number; clone(): Vector3Like }
  export interface AnimationTemplate {
    name: string;
    delay: number;
    dt: number[];
    vs: Record<string, (number | boolean)[]>;
  }
  interface Animation { template: AnimationTemplate }

  export class TalkingHead {
    constructor(node: HTMLElement, options?: Record<string, unknown>);
    audioCtx: AudioContext;
    audioAnalyzerNode: AnalyserNode;
    isSpeaking: boolean;
    stateName: string;
    makeEyeContact(ms: number): void;
    opt: { update: ((dt: number) => void) | null };
    animQueue: Animation[];
    animFactory(template: AnimationTemplate): Animation;
    mtAvatar: Record<string, { newvalue?: number; needsUpdate?: boolean }>;
    /** Eye height + 0.2 m, set when an avatar loads. */
    avatarHeight: number;
    camera: { position: Vector3Like };
    armature: { getObjectByName(name: string): { getWorldPosition(target: Vector3Like): Vector3Like } | undefined };
    poseTemplates: Record<string, unknown>;
    /** ms into the current camera move; null when the camera is not moving. */
    cameraClock: number | null;
    setView(view: "full" | "mid" | "upper" | "head", opt?: { cameraX?: number; cameraY?: number; cameraDistance?: number; cameraRotateX?: number; cameraRotateY?: number }): void;
    showAvatar(avatar: Record<string, unknown>, onprogress?: null, onpreprocess?: (gltf: { scene: { traverse(visitor: (object: { morphTargetDictionary?: Record<string, number> }) => void): void } }) => void): Promise<void>;
    setMood(mood: string): void;
    setFixedValue(name: string, value: number | null, ms?: number): void;
    playGesture(name: string, dur?: number, mirror?: boolean, ms?: number): void;
    stopGesture(ms?: number): void;
    dispose(): void;
  }
}

declare module "@met4citizen/headaudio/modules/headaudio.mjs" {
  export class HeadAudio extends AudioWorkletNode {
    constructor(context: AudioContext, options?: Record<string, unknown>);
    onvalue: ((name: string, value: number) => void) | null;
    loadModel(url: string): Promise<void>;
    update(dt: number): void;
  }
}
