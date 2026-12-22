"use client";
export default function DeviceSelection({ media }: { media: any }) {
  return (
    <details className="devicechoices">
      <summary>Choose capture devices</summary>
      <p className="muted">
        Refresh lists devices without starting a recording. Browser speech
        recognition may use the operating system default microphone.
      </p>
      <button type="button" onClick={media.refreshDevices}>
        Refresh device list
      </button>
      <div className="fieldgrid">
        {[
          [
            "videoinput",
            "Capture camera",
            media.cameraDevice,
            media.setCameraDevice,
          ],
          [
            "audioinput",
            "Capture microphone",
            media.microphoneDevice,
            media.setMicrophoneDevice,
          ],
        ].map(([kind, label, value, set]: any) => (
          <label key={kind}>
            {label}
            <select
              disabled={media.camera || media.recording}
              value={value}
              onChange={(e) => set(e.target.value)}
            >
              <option value="">System default</option>
              {media.devices
                .filter((d: MediaDeviceInfo) => d.kind === kind)
                .map((d: MediaDeviceInfo, i: number) => (
                  <option key={d.deviceId || i} value={d.deviceId}>
                    {d.label ||
                      `${label} ${i + 1} (label available after permission)`}
                  </option>
                ))}
            </select>
          </label>
        ))}
      </div>
      <small>
        Stop active capture before changing devices. Device IDs stay in this
        page's memory.
      </small>
    </details>
  );
}
