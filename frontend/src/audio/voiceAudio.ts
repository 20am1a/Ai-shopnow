const INPUT_TARGET_SAMPLE_RATE = 16000;
const OUTPUT_SAMPLE_RATE = 24000;

const CAPTURE_WORKLET_CODE = `
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._tail = new Float32Array(0);
    this._pos = 0;
    this._chunk = new Int16Array(1600);
    this._chunkIndex = 0;
    this._sumSquares = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel || channel.length === 0) {
      return true;
    }

    const ratio = sampleRate / ${INPUT_TARGET_SAMPLE_RATE};
    const combined = new Float32Array(this._tail.length + channel.length);
    combined.set(this._tail, 0);
    combined.set(channel, this._tail.length);

    let pos = this._pos;
    while (pos + 1 < combined.length) {
      const idx = Math.floor(pos);
      const frac = pos - idx;
      const sample = combined[idx] * (1 - frac) + combined[idx + 1] * frac;
      const clamped = Math.max(-1, Math.min(1, sample));
      const int16 = clamped < 0 ? Math.round(clamped * 32768) : Math.round(clamped * 32767);

      this._chunk[this._chunkIndex++] = int16;
      this._sumSquares += clamped * clamped;

      if (this._chunkIndex >= this._chunk.length) {
        const rms = Math.sqrt(this._sumSquares / this._chunk.length);
        const outBuffer = this._chunk.buffer.slice(0);
        this.port.postMessage({ buffer: outBuffer, level: Math.min(1, rms * 4) }, [outBuffer]);
        this._chunkIndex = 0;
        this._sumSquares = 0;
      }
      pos += ratio;
    }

    const consumed = Math.floor(pos);
    this._tail = combined.slice(consumed);
    this._pos = pos - consumed;
    return true;
  }
}

registerProcessor("pcm-capture-processor", PcmCaptureProcessor);
`;

export function getFriendlyMicError(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError" || error.name === "PermissionDeniedError") {
      return "Microphone permission was denied. Please allow microphone access in your browser site settings and try again.";
    }
    if (error.name === "NotFoundError" || error.name === "DevicesNotFoundError") {
      return "No microphone was detected on this device.";
    }
    if (error.name === "NotReadableError" || error.name === "TrackStartError") {
      return "Your microphone is busy in another application. Close the other app and try again.";
    }
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Unable to access the microphone. Please check browser permissions.";
}

export interface MicrophoneController {
  setMuted: (muted: boolean) => void;
  stop: () => Promise<void>;
}

export async function startMicrophoneCapture(
  onAudioChunk: (pcmBuffer: ArrayBuffer) => void,
  onLevel: (level: number) => void,
): Promise<MicrophoneController> {
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
    throw new Error(
      "Microphone capture is unavailable here. Open this page over localhost or HTTPS in a modern browser.",
    );
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
      channelCount: 1,
    },
  });

  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const audioContext = new AudioCtx();
  if (audioContext.state === "suspended") {
    await audioContext.resume();
  }

  const sourceNode = audioContext.createMediaStreamSource(stream);
  let muted = false;
  let stopped = false;
  let workletNode: AudioWorkletNode | null = null;
  let fallbackNode: ScriptProcessorNode | null = null;
  let silentGain: GainNode | null = null;

  if (audioContext.audioWorklet) {
    const blob = new Blob([CAPTURE_WORKLET_CODE], { type: "application/javascript" });
    const moduleUrl = URL.createObjectURL(blob);
    try {
      await audioContext.audioWorklet.addModule(moduleUrl);
    } finally {
      URL.revokeObjectURL(moduleUrl);
    }

    workletNode = new AudioWorkletNode(audioContext, "pcm-capture-processor");
    workletNode.port.onmessage = (event: MessageEvent<{ buffer: ArrayBuffer; level: number }>) => {
      if (stopped || muted) {
        onLevel(0);
        return;
      }
      onLevel(event.data.level);
      onAudioChunk(event.data.buffer);
    };

    // Route through a zero-gain node so Chromium keeps the audio graph active without mic feedback.
    silentGain = audioContext.createGain();
    silentGain.gain.value = 0;
    sourceNode.connect(workletNode);
    workletNode.connect(silentGain);
    silentGain.connect(audioContext.destination);
  } else {
    fallbackNode = audioContext.createScriptProcessor(4096, 1, 1);
    let tail = new Float32Array(0);
    let pos = 0;
    const ratio = audioContext.sampleRate / INPUT_TARGET_SAMPLE_RATE;

    fallbackNode.onaudioprocess = (event: AudioProcessingEvent) => {
      if (stopped || muted) {
        onLevel(0);
        return;
      }
      const input = event.inputBuffer.getChannelData(0);
      const combined = new Float32Array(tail.length + input.length);
      combined.set(tail, 0);
      combined.set(input, tail.length);

      const outSamples: number[] = [];
      let sumSquares = 0;
      while (pos + 1 < combined.length) {
        const idx = Math.floor(pos);
        const frac = pos - idx;
        const sample = Math.max(-1, Math.min(1, combined[idx] * (1 - frac) + combined[idx + 1] * frac));
        outSamples.push(sample < 0 ? Math.round(sample * 32768) : Math.round(sample * 32767));
        sumSquares += sample * sample;
        pos += ratio;
      }
      const consumed = Math.floor(pos);
      tail = combined.slice(consumed);
      pos -= consumed;

      if (outSamples.length > 0) {
        const pcm = new Int16Array(outSamples);
        onLevel(Math.min(1, Math.sqrt(sumSquares / outSamples.length) * 4));
        onAudioChunk(pcm.buffer);
      }
    };

    silentGain = audioContext.createGain();
    silentGain.gain.value = 0;
    sourceNode.connect(fallbackNode);
    fallbackNode.connect(silentGain);
    silentGain.connect(audioContext.destination);
  }

  return {
    setMuted(nextMuted: boolean) {
      muted = nextMuted;
      for (const track of stream.getAudioTracks()) {
        track.enabled = !nextMuted;
      }
      if (nextMuted) {
        onLevel(0);
      }
    },
    async stop() {
      if (stopped) {
        return;
      }
      stopped = true;
      onLevel(0);
      workletNode?.disconnect();
      fallbackNode?.disconnect();
      silentGain?.disconnect();
      sourceNode.disconnect();
      for (const track of stream.getTracks()) {
        track.stop();
      }
      if (audioContext.state !== "closed") {
        await audioContext.close().catch(() => undefined);
      }
    },
  };
}

export class PcmAudioPlayer {
  private audioContext: AudioContext | null = null;
  private nextStartTime = 0;
  private activeSources = new Set<AudioBufferSourceNode>();
  private turnEnded = true;
  private readonly onSpeakingChange: (speaking: boolean) => void;
  private readonly onLevel: (level: number) => void;

  constructor(
    onSpeakingChange: (speaking: boolean) => void,
    onLevel: (level: number) => void,
  ) {
    this.onSpeakingChange = onSpeakingChange;
    this.onLevel = onLevel;
  }

  private ensureContext(): AudioContext {
    if (!this.audioContext || this.audioContext.state === "closed") {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      try {
        this.audioContext = new AudioCtx({ sampleRate: OUTPUT_SAMPLE_RATE });
      } catch {
        this.audioContext = new AudioCtx();
      }
    }
    if (this.audioContext.state === "suspended") {
      void this.audioContext.resume();
    }
    return this.audioContext;
  }

  async prepare(): Promise<void> {
    const ctx = this.ensureContext();
    if (ctx.state === "suspended") {
      await ctx.resume();
    }
  }

  enqueuePcmChunk(arrayBuffer: ArrayBuffer): void {
    const sampleCount = Math.floor(arrayBuffer.byteLength / 2);
    if (sampleCount === 0) {
      return;
    }

    const ctx = this.ensureContext();
    const view = new DataView(arrayBuffer);
    const floatSamples = new Float32Array(sampleCount);
    let sumSquares = 0;

    for (let i = 0; i < sampleCount; i += 1) {
      const sample = view.getInt16(i * 2, true) / 32768;
      floatSamples[i] = sample;
      sumSquares += sample * sample;
    }

    const audioBuffer = ctx.createBuffer(1, sampleCount, OUTPUT_SAMPLE_RATE);
    audioBuffer.copyToChannel(floatSamples, 0);

    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);

    const now = ctx.currentTime;
    const startAt = Math.max(now + 0.02, this.nextStartTime);
    this.nextStartTime = startAt + audioBuffer.duration;
    this.turnEnded = false;

    this.activeSources.add(source);
    this.onSpeakingChange(true);
    this.onLevel(Math.min(1, Math.sqrt(sumSquares / sampleCount) * 3.5));

    source.onended = () => {
      this.activeSources.delete(source);
      if (this.activeSources.size === 0 && this.turnEnded) {
        this.onSpeakingChange(false);
        this.onLevel(0);
      }
    };

    source.start(startAt);
  }

  markTurnComplete(): void {
    this.turnEnded = true;
    if (this.activeSources.size === 0) {
      this.onSpeakingChange(false);
      this.onLevel(0);
    }
  }

  interrupt(): void {
    this.turnEnded = true;
    this.nextStartTime = 0;
    for (const source of this.activeSources) {
      source.onended = null;
      try {
        source.stop();
        source.disconnect();
      } catch {
        // Ignore nodes that have already finished playing.
      }
    }
    this.activeSources.clear();
    this.onSpeakingChange(false);
    this.onLevel(0);
  }

  async close(): Promise<void> {
    this.interrupt();
    if (this.audioContext && this.audioContext.state !== "closed") {
      await this.audioContext.close().catch(() => undefined);
    }
    this.audioContext = null;
  }
}
