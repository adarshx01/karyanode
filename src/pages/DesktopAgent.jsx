import { useState, useEffect, useRef } from "react";
import { api, createWebSocket, startVoiceInput } from "../utils/api";
import {
  Monitor,
  MousePointerClick,
  Keyboard,
  Play,
  Camera,
  ScanEye,
  Mic,
  MicOff,
} from "lucide-react";

export default function DesktopAgent() {
  const [task, setTask] = useState("");
  const [maxSteps, setMaxSteps] = useState(6);
  const [running, setRunning] = useState(false);
  const [steps, setSteps] = useState([]);
  const [screenshot, setScreenshot] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [output, setOutput] = useState("");
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef(null);

  // Live step streaming over the WebSocket while a task runs
  useEffect(() => {
    const ws = createWebSocket((msg) => {
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "desktop_step") {
        if (msg.screenshot_b64) {
          setScreenshot(`data:image/png;base64,${msg.screenshot_b64}`);
        }
        setSteps((prev) => {
          const others = prev.filter((s) => s.step !== msg.step);
          return [
            ...others,
            {
              step: msg.step,
              action: msg.action,
              note: msg.note,
              reasoning: msg.reasoning,
              result: null,
            },
          ].sort((a, b) => a.step - b.step);
        });
        setOutput((p) => p + `\n→ Step ${msg.step}: ${msg.action} — ${msg.note || ""}`);
      } else if (msg.type === "desktop_step_result") {
        setSteps((prev) =>
          prev.map((s) =>
            s.step === msg.step ? { ...s, result: msg.result } : s,
          ),
        );
      } else if (msg.type === "desktop_error") {
        setOutput((p) => p + `\n✗ Step ${msg.step} error: ${msg.error}`);
      } else if (msg.type === "desktop_done") {
        setOutput((p) => p + `\n✓ Done: ${msg.note || "task complete"}`);
      }
    });
    return () => {
      try {
        ws.onclose = null;
        ws.close();
      } catch {
        /* noop */
      }
    };
  }, []);

  const toggleVoice = () => {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    setListening(true);
    setOutput("🎤 Listening… speak your task.");
    recognitionRef.current = startVoiceInput(
      (transcript, isFinal) => {
        setTask(transcript);
        if (isFinal) setOutput(`Heard: "${transcript}"`);
      },
      () => setListening(false),
    );
    if (!recognitionRef.current) setListening(false);
  };

  const capture = async () => {
    setOutput("Capturing screen...");
    const r = await api("/desktop/capture", { method: "POST", body: {} });
    if (r.success) {
      setScreenshot(`data:image/png;base64,${r.base64}`);
      setOutput(
        `Captured ${r.size?.width}x${r.size?.height} at ${r.timestamp}`,
      );
    } else {
      setOutput(`Capture failed: ${r.error}`);
    }
  };

  const analyze = async () => {
    setOutput("Analyzing screen with Gemini Vision...");
    const r = await api("/desktop/analyze", { method: "POST", body: { task } });
    setAnalysis(r);
    setOutput(JSON.stringify(r, null, 2));
  };

  const runTask = async () => {
    if (!task.trim()) {
      setOutput("Enter a task first.");
      return;
    }
    setRunning(true);
    setSteps([]);
    setOutput(
      `Running desktop task: "${task}"\nThe agent will control your mouse & keyboard. Move mouse to a top corner to abort (failsafe).`,
    );
    const r = await api("/desktop/run-task", {
      method: "POST",
      body: { task, max_steps: Number(maxSteps) },
    });
    setSteps(r.steps || []);
    setOutput((prev) => prev + `\n\nCompleted ${r.total_steps} steps.`);
    setRunning(false);
  };

  return (
    <div className="animate-fade">
      <div className="card" style={{ marginBottom: 20 }}>
        <h3 className="card-title" style={{ marginBottom: 8 }}>
          <Monitor size={18} /> Desktop Agent
        </h3>
        <p
          style={{
            color: "var(--text-secondary)",
            fontSize: 13,
            marginBottom: 16,
          }}
        >
          A screen-perceiving agent that sees your desktop with Gemini Vision
          and drives the mouse & keyboard to complete tasks. Type a goal or tap
          the mic to speak it, and it will act step by step, live.
        </p>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
            <textarea
              className="input"
              rows={3}
              style={{ flex: 1 }}
              placeholder='e.g. "Open Notepad and type a leave application" or "In the open form, fill the name field with Ramesh Kumar and click Save"'
              value={task}
              onChange={(e) => setTask(e.target.value)}
            />
            <button
              className={listening ? "btn btn-danger" : "btn btn-secondary"}
              onClick={toggleVoice}
              title={listening ? "Stop listening" : "Speak your task"}
              style={{ alignSelf: "stretch" }}
            >
              {listening ? <MicOff size={16} /> : <Mic size={16} />}
            </button>
          </div>
          <div
            style={{
              display: "flex",
              gap: 10,
              alignItems: "center",
              flexWrap: "wrap",
            }}
          >
            <label style={{ fontSize: 13, color: "var(--text-secondary)" }}>
              Max steps
            </label>
            <input
              className="input"
              type="number"
              min={1}
              max={20}
              value={maxSteps}
              onChange={(e) => setMaxSteps(e.target.value)}
              style={{ width: 80 }}
            />
            <button
              className="btn btn-primary"
              disabled={running}
              onClick={runTask}
            >
              <Play size={14} /> {running ? "Running…" : "Run Task"}
            </button>
            <button className="btn btn-secondary" onClick={capture}>
              <Camera size={14} /> Capture
            </button>
            <button className="btn btn-secondary" onClick={analyze}>
              <ScanEye size={14} /> Analyze Screen
            </button>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>
            <MousePointerClick size={16} /> Manual Controls
          </h3>
          <ManualControls setOutput={setOutput} />
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>
            <Camera size={16} /> Screen Preview
          </h3>
          {screenshot ? (
            <img
              src={screenshot}
              alt="screen"
              style={{
                width: "100%",
                borderRadius: 8,
                border: "1px solid var(--border-subtle)",
              }}
            />
          ) : (
            <div
              style={{
                color: "var(--text-secondary)",
                fontSize: 13,
                padding: 20,
                textAlign: "center",
              }}
            >
              Click "Capture" to preview the current screen.
            </div>
          )}
        </div>
      </div>

      {steps.length > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            🧭 Agent Steps
          </h3>
          {steps.map((s, i) => (
            <div
              key={i}
              style={{
                padding: "10px 0",
                borderBottom: "1px solid var(--border-subtle)",
              }}
            >
              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <span className="badge">{s.step}</span>
                <strong style={{ color: "var(--accent-primary)" }}>
                  {s.action}
                </strong>
                <span
                  style={{
                    color:
                      s.result?.success === false
                        ? "var(--accent-danger)"
                        : "var(--accent-success)",
                  }}
                >
                  {s.result?.success === false ? "✗" : "✓"}
                </span>
              </div>
              {s.note && (
                <div
                  style={{
                    fontSize: 13,
                    color: "var(--text-secondary)",
                    marginTop: 4,
                  }}
                >
                  {s.note}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-header">
          <h3 className="card-title">📺 Output</h3>
          <button
            className="btn btn-sm btn-secondary"
            onClick={() => setOutput("")}
          >
            Clear
          </button>
        </div>
        <div className="terminal" style={{ whiteSpace: "pre-wrap" }}>
          {output || "Ready."}
        </div>
      </div>
    </div>
  );
}

function ManualControls({ setOutput }) {
  const [text, setText] = useState("");
  const [keys, setKeys] = useState("");

  const doType = async () => {
    const r = await api("/desktop/type", { method: "POST", body: { text } });
    setOutput(JSON.stringify(r, null, 2));
  };
  const doPress = async () => {
    const r = await api("/desktop/press", { method: "POST", body: { keys } });
    setOutput(JSON.stringify(r, null, 2));
  };
  const doScroll = async (amount) => {
    const r = await api("/desktop/scroll", {
      method: "POST",
      body: { amount },
    });
    setOutput(JSON.stringify(r, null, 2));
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", gap: 8 }}>
        <input
          className="input"
          placeholder="Text to type..."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="btn btn-secondary" onClick={doType}>
          <Keyboard size={14} /> Type
        </button>
      </div>
      <div style={{ display: "flex", gap: 8 }}>
        <input
          className="input"
          placeholder="Keys e.g. ctrl+s, enter, win"
          value={keys}
          onChange={(e) => setKeys(e.target.value)}
        />
        <button className="btn btn-secondary" onClick={doPress}>
          Press
        </button>
      </div>
      <div style={{ display: "flex", gap: 8 }}>
        <button
          className="btn btn-sm btn-secondary"
          onClick={() => doScroll(-500)}
        >
          Scroll Down
        </button>
        <button
          className="btn btn-sm btn-secondary"
          onClick={() => doScroll(500)}
        >
          Scroll Up
        </button>
      </div>
    </div>
  );
}
