declare module "@met4citizen/talkinghead" {
  export class TalkingHead {
    constructor(node: HTMLElement, options?: Record<string, unknown>);
    audioCtx: AudioContext;
    opt: { update: ((dt: number) => void) | null };
    mtAvatar: Record<string, { newvalue?: number; needsUpdate?: boolean }>;
    showAvatar(avatar: Record<string, unknown>, onprogress?: null, onpreprocess?: (gltf: { scene: { traverse(visitor: (object: { morphTargetDictionary?: Record<string, number> }) => void): void } }) => void): Promise<void>;
    setMood(mood: string): void;
    setFixedValue(name: string, value: number | null, ms?: number): void;
    lookAtCamera(ms?: number): void;
    playGesture(name: string, dur?: number, mirror?: boolean, ms?: number): void;
    speakWithHands(delay?: number, prob?: number): void;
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
