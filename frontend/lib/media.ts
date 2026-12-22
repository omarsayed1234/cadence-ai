"use client";
import { useEffect, useRef, useState } from "react";
import { API } from "./api";
export function useMedia(language: string, stt = "browser", voice = "") {
  const generation = useRef(0);
  const cameraStarting = useRef(false);
  const audioStarting = useRef(false);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const mic = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const recognition = useRef<any>(null);
  const context = useRef<AudioContext | null>(null);
  const frame = useRef<number>(0);
  const audioBlob = useRef<Blob | null>(null);
  const audioUrl = useRef("");
  const started = useRef(0);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [cameraDevice, setCameraDevice] = useState("");
  const [microphoneDevice, setMicrophoneDevice] = useState("");
  async function refreshDevices() {
    if (!navigator.mediaDevices?.enumerateDevices) {
      setError(
        "Device enumeration is unavailable in this browser. Text practice remains available.",
      );
      return;
    }
    try {
      setDevices(await navigator.mediaDevices.enumerateDevices());
    } catch {
      setError(
        "Device list unavailable. Check browser permissions or use the default device.",
      );
    }
  }
  useEffect(() => {
    const changed = () => {
      void refreshDevices();
    };
    navigator.mediaDevices?.addEventListener?.("devicechange", changed);
    return () =>
      navigator.mediaDevices?.removeEventListener?.("devicechange", changed);
  }, []);
  const [camera, setCamera] = useState(false);
  const [recording, setRecording] = useState(false);
  const [activity, setActivity] = useState(0);
  const [error, setError] = useState("");
  const [transcript, setTranscript] = useState("");
  const [audio, setAudio] = useState("");
  const [duration, setDuration] = useState<number | null>(null);
  const [speechFailed, setSpeechFailed] = useState(false);
  function clearAudio() {
    audioBlob.current = null;
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    audioUrl.current = "";
    setAudio("");
  }
  function stopRecording() {
    recognition.current?.stop();
    if (recorder.current?.state === "recording") recorder.current.stop();
    mic.current?.getTracks().forEach((t) => t.stop());
    mic.current = null;
    setRecording(false);
    setActivity(0);
    cancelAnimationFrame(frame.current);
    context.current?.close();
    context.current = null;
    if (started.current) {
      setDuration((performance.now() - started.current) / 1000);
      started.current = 0;
    }
  }
  function stopCamera() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setCamera(false);
  }
  function release() {
    generation.current++;
    if (recorder.current) recorder.current.onstop = null;
    stopRecording();
    stopCamera();
    window.speechSynthesis?.cancel();
    clearAudio();
  }
  useEffect(
    () => () => {
      generation.current++;
      if (recorder.current) {
        recorder.current.onstop = null;
        if (recorder.current.state === "recording") recorder.current.stop();
      }
      recognition.current?.abort();
      mic.current?.getTracks().forEach((t) => t.stop());
      stream.current?.getTracks().forEach((t) => t.stop());
      cancelAnimationFrame(frame.current);
      context.current?.close();
      window.speechSynthesis?.cancel();
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    },
    [],
  );
  useEffect(() => {
    if (video.current && stream.current)
      video.current.srcObject = stream.current;
  });
  async function enableCamera() {
    if (cameraStarting.current || stream.current) return;
    cameraStarting.current = true;
    const version = generation.current;
    setError("");
    try {
      const acquired = await navigator.mediaDevices.getUserMedia({
        video: {
          width: 640,
          height: 360,
          ...(cameraDevice ? { deviceId: { exact: cameraDevice } } : {}),
        },
        audio: false,
      });
      if (version !== generation.current) {
        acquired.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = acquired;
      acquired.getVideoTracks().forEach(
        (t) =>
          (t.onended = () => {
            stopCamera();
            setError("Camera disconnected. Text practice remains available.");
          }),
      );
      setCamera(true);
      void refreshDevices();
      if (video.current) video.current.srcObject = stream.current;
    } catch (e) {
      const name = (e as DOMException).name;
      setError(
        name === "NotFoundError"
          ? "No camera was found. Continue in text mode."
          : name === "NotReadableError"
            ? "Camera is busy or disconnected. Close other camera apps or continue in text mode."
            : "Camera permission was denied or the device is unavailable. Text mode remains available.",
      );
    } finally {
      cameraStarting.current = false;
    }
  }
  async function startRecording() {
    if (recording || audioStarting.current) return;
    window.speechSynthesis?.cancel();
    audioStarting.current = true;
    const version = generation.current;
    setError("");
    setSpeechFailed(false);
    clearAudio();
    setTranscript("");
    setDuration(null);
    try {
      const acquired = await navigator.mediaDevices.getUserMedia({
        audio: microphoneDevice
          ? { deviceId: { exact: microphoneDevice } }
          : true,
        video: false,
      });
      if (version !== generation.current) {
        acquired.getTracks().forEach((t) => t.stop());
        return;
      }
      mic.current = acquired;
      void refreshDevices();
      acquired.getAudioTracks().forEach(
        (t) =>
          (t.onended = () => {
            if (started.current) {
              setError(
                "Microphone disconnected. Review the available transcript or type your answer.",
              );
              stopRecording();
            }
          }),
      );
      started.current = performance.now();
      context.current = new AudioContext();
      const analyser = context.current.createAnalyser();
      context.current.createMediaStreamSource(mic.current).connect(analyser);
      analyser.fftSize = 256;
      const arr = new Uint8Array(analyser.frequencyBinCount);
      const meter = () => {
        analyser.getByteFrequencyData(arr);
        setActivity(arr.reduce((a, b) => a + b, 0) / arr.length / 128);
        frame.current = requestAnimationFrame(meter);
      };
      meter();
      if (typeof MediaRecorder !== "undefined") {
        const chunks: Blob[] = [];
        recorder.current = new MediaRecorder(mic.current);
        recorder.current.ondataavailable = (e) => {
          if (e.data.size) chunks.push(e.data);
        };
        const recordingMime = recorder.current.mimeType;
        recorder.current.onstop = () => {
          if (version !== generation.current) return;
          audioBlob.current = new Blob(chunks, {
            type: recordingMime || "audio/webm",
          });
          audioUrl.current = URL.createObjectURL(audioBlob.current);
          setAudio(audioUrl.current);
        };
        recorder.current.start();
      }
      const Speech =
        (window as any).SpeechRecognition ||
        (window as any).webkitSpeechRecognition;
      if (Speech && stt === "browser") {
        const r = new Speech();
        recognition.current = r;
        r.lang = language;
        r.continuous = true;
        r.interimResults = true;
        r.onresult = (e: any) => {
          let text = "";
          for (let i = 0; i < e.results.length; i++)
            text += e.results[i][0].transcript + " ";
          setTranscript(text.trim());
        };
        r.onerror = () => {
          setSpeechFailed(true);
          setError(
            "Speech transcription failed. Stop recording, retry, or type and edit your answer before submitting.",
          );
        };
        r.start();
      } else if (stt === "browser") {
        setSpeechFailed(true);
        setError(
          "Browser transcription is unsupported. Audio playback and manual text input are available.",
        );
      }
      setRecording(true);
    } catch {
      stopRecording();
      setError(
        "Microphone permission was denied or recording is unavailable. Continue with a typed answer.",
      );
    } finally {
      audioStarting.current = false;
    }
  }
  function speak(text: string) {
    if (recording) {
      setError("Stop recording before replaying the question.");
      return;
    }
    setError("");
    if (!window.speechSynthesis) {
      setError("Speech synthesis is unavailable; read the question on screen.");
      return;
    }
    const voices = window.speechSynthesis.getVoices();
    if (
      voices.length &&
      !voices.some((v) => v.lang.startsWith(language.split("-")[0]))
    ) {
      setError(
        "No matching speech voice is installed for this language. Read the question on screen.",
      );
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language;
    if (voice) {
      const selected = voices.find((v) => v.name === voice);
      if (selected) utterance.voice = selected;
      else
        setError(
          "Configured voice is not installed; using the browser default.",
        );
    }
    utterance.onerror = () =>
      setError(
        "Question playback failed. The full text is available on screen.",
      );
    window.speechSynthesis.speak(utterance);
  }
  function reset() {
    generation.current++;
    if (recorder.current) recorder.current.onstop = null;
    setTranscript("");
    setDuration(null);
    setSpeechFailed(false);
    clearAudio();
  }
  async function observe(token: string) {
    if (!video.current || !camera) return null;
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 360;
    canvas.getContext("2d")?.drawImage(video.current, 0, 0, 640, 360);
    const blob = await new Promise<Blob | null>((r) =>
      canvas.toBlob(r, "image/jpeg", 0.65),
    );
    if (!blob) return null;
    const r = await fetch(API + "/api/vision/observe", {
      method: "POST",
      headers: { "X-Session-ID": token, "Content-Type": "image/jpeg" },
      body: blob,
    });
    if (!r.ok) {
      const e = await r.json();
      throw new Error(e.detail || "Expression inference unavailable");
    }
    return r.json();
  }
  return {
    devices,
    cameraDevice,
    setCameraDevice,
    microphoneDevice,
    setMicrophoneDevice,
    refreshDevices,
    audioBlob,
    video,
    camera,
    recording,
    activity,
    error,
    transcript,
    setTranscript,
    audio,
    duration,
    speechFailed,
    enableCamera,
    stopCamera,
    startRecording,
    stopRecording,
    release,
    speak,
    reset,
    observe,
  };
}
