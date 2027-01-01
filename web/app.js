const state = {
  screen: "home",
  imageTab: "generate",
  videoTab: "generate",
  musicTab: "songs",
  settings: {},
  about: {},
  dashboard: {},
  models: [],
  selectedModel: null,
  jobs: [],
  logs: [],
  logSource: "all",
  projects: [],
  assets: [],
  filmstrip: [],
  preview: null,
  autoPlan: null,
  autoJob: null,
  autoVideo: null,
  estimate: null,
  gpu: {},
  queue: {},
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return res.json();
  return res.text();
}

function hms(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return "--:--";
  const total = Math.max(0, Math.round(Number(seconds)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function mediaUrl(path) {
  return `/api/media?path=${encodeURIComponent(path)}`;
}

function thumbUrl(path) {
  return `/api/thumb?path=${encodeURIComponent(path)}`;
}

function assetKind(asset) {
  if (asset?.media_kind) return asset.media_kind;
  const path = String(asset?.path || asset || "").toLowerCase();
  if (/\.(png|jpe?g|webp|gif|bmp)$/.test(path)) return "image";
  if (/\.(mp4|webm|mov|mkv)$/.test(path)) return "video";
  if (/\.(wav|mp3|flac|ogg|m4a)$/.test(path)) return "audio";
  if (/\.(txt|srt|json|md|vtt)$/.test(path)) return "text";
  return asset?.kind || "file";
}

function viewAttrs(asset, listName) {
  const path = asset.path || asset;
  return `data-view="${encodeURIComponent(path)}" data-view-list="${listName || "library"}"`;
}

function thumbTag(asset) {
  const path = asset.path || asset;
  const kind = assetKind(typeof asset === "string" ? { path: asset } : asset);
  if (kind === "image" || kind === "video" || kind === "audio") {
    return `<img class="thumb" src="${thumbUrl(path)}" alt="" />`;
  }
  const label = String(path).toLowerCase().endsWith(".json") ? "JSON" : "TXT";
  return `<div class="thumb file-icon">${label}</div>`;
}

function assetLabel(asset) {
  if (asset?.label) return asset.label;
  const model = String(asset?.model || "");
  if (model === "kenburns" || String(asset?.kind || "").startsWith("autovideo")) return asset.prompt || "Auto Video";
  return asset?.prompt || asset?.path || "";
}

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

function setScreen(name) {
  state.screen = name;
  $$(".nav").forEach((btn) => btn.classList.toggle("active", btn.dataset.screen === name));
  render();
}

function advancedOpen(module) {
  const map = state.settings.advanced_open || {};
  return !!map[module];
}

async function rememberAdvanced(module, open) {
  const map = { ...(state.settings.advanced_open || {}), [module]: open };
  state.settings.advanced_open = map;
  await api("/api/settings", { method: "PUT", body: JSON.stringify({ values: { advanced_open: map } }) });
}

function field(label, inner) {
  return `<label class="field">${label}${inner}</label>`;
}

function renderHome() {
  const d = state.dashboard;
  const gpu = d.gpu || state.gpu || {};
  const name = d.greeting_name || "Corey";
  const tiles = [
    ["Auto Video", "Topic to finished MP4", "autovideo", "script, scenes, voice"],
    ["New image", "Klein, 4 steps", "image", "~14 s"],
    ["New video", "Wan 2.2 clip", "video", "~6 min"],
    ["New song", "ACE-Step 1.5", "music", "~1 min 30 s"],
    ["Voice-over", "F5-TTS clone", "music", "~35 s"],
    ["Transcribe", "whisper", "music", "faster than realtime"],
    ["Upscale", "RealESRGAN x4", "image", "seconds"],
  ];
  const projects = (d.projects || []).map((p) => {
    const asset = (p.assets && p.assets[0]) || null;
    return `<div class="card project-card" ${asset ? viewAttrs(asset, "home") : ""}>
      ${asset ? `<img src="${thumbUrl(asset.path)}" alt="" />` : `<div class="preview"></div>`}
      <div><strong>${p.name}</strong><div class="muted">${p.kind} · ${p.asset_count || 0} assets</div></div>
    </div>`;
  }).join("");
  const recent = (d.recent_assets || state.assets || []).slice(0, 6).map((asset) => `
    <div class="card panel" ${viewAttrs(asset, "home")}>
      <div class="muted">${assetKind(asset)} · ${asset.model || ""}</div>
      ${thumbTag(asset)}
    </div>`).join("");
  return `
    <h1>${greeting()}, ${name}</h1>
    <div class="sub">GPU ${gpu.vram_used_gb ?? "—"} / ${gpu.vram_total_gb ?? "—"} GB</div>
    <div class="grid-3">
      ${tiles.map(([title, sub, screen, eta]) => `
        <div class="tile" data-go="${screen}">
          <h3>${title}</h3>
          <p>${sub}</p>
          <p class="mono">${eta}</p>
        </div>`).join("")}
    </div>
    <h2 style="margin-top:22px">Recent outputs</h2>
    <div class="grid-3">${recent || `<div class="muted">Finished images, clips and audio appear here.</div>`}</div>
    <h2 style="margin-top:22px">Continue working</h2>
    <div class="grid-3">${projects || `<div class="muted">No projects yet.</div>`}</div>
    <p class="muted" style="margin-top:18px">Recent: ${d.counts?.images || 0} images, ${d.counts?.videos || 0} clips, ${d.counts?.songs || 0} songs</p>
  `;
}

function imageForm() {
  const est = state.estimate ? `Estimate ${state.estimate.hms} for current settings` : "Estimate —";
  return `
    <div class="tabs">
      ${["generate", "edit", "upscale", "tools"].map((t) => `<button class="tab ${state.imageTab === t ? "active" : ""}" data-image-tab="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}
    </div>
    <div class="grid-2">
      <div>
        <div class="preview" id="image-preview" ${state.preview ? viewAttrs({ path: state.preview }, "image") : ""}>${state.preview ? `<img src="${mediaUrl(state.preview)}" alt="preview" />` : `<span class="muted">Preview canvas</span>`}</div>
        <div class="filmstrip" id="filmstrip">${state.filmstrip.map((p) => `<img src="${thumbUrl(p)}" data-preview="${p}" ${viewAttrs({ path: p }, "image")} alt="" />`).join("")}</div>
        <div class="row" style="margin-top:14px">
          <button class="primary" id="btn-generate-image">Generate</button>
          <span class="muted mono" id="image-estimate">${est}</span>
        </div>
      </div>
      <div class="panel">
        ${field("Model", `<select id="img-model">
          <option value="flux2-klein">FLUX.2 Klein 4B FP8</option>
          <option value="z-image-turbo">Z-Image Turbo</option>
          <option value="juggernaut-xi">Juggernaut XI</option>
          <option value="pony-realism">Pony Realism</option>
          <option value="flux1-dev-gguf">FLUX.1 Dev GGUF</option>
        </select>`)}
        ${field("Prompt", `<textarea id="img-prompt" placeholder="a red fox in snow...">a red fox in snow, cinematic light</textarea>`)}
        <div class="row"><button class="ghost" id="btn-ai-help">AI help</button></div>
        ${field("Negative prompt", `<input id="img-negative" type="text" placeholder="optional, SDXL only" />`)}
        <div class="chips" id="img-size">
          <button class="chip active" data-w="1024" data-h="1024">1:1</button>
          <button class="chip" data-w="1280" data-h="736">16:9</button>
          <button class="chip" data-w="736" data-h="1280">9:16</button>
        </div>
        <div class="row">
          ${field("Seed", `<input id="img-seed" type="number" value="-1" />`)}
          ${field("Count", `<input id="img-count" type="number" min="1" max="12" value="4" />`)}
        </div>
        <div class="row">
          ${field("Steps", `<input id="img-steps" type="number" value="4" />`)}
          ${field("Guidance", `<input id="img-guidance" type="number" step="0.1" value="1.0" />`)}
        </div>
        <details class="advanced" id="img-advanced" ${advancedOpen("image") ? "open" : ""}>
          <summary>Advanced</summary>
          ${field("Sampler", `<select id="img-sampler"><option>euler</option><option>dpmpp_2m</option><option>uni_pc</option></select>`)}
          ${field("Scheduler", `<select id="img-scheduler"><option>simple</option><option>karras</option><option>normal</option></select>`)}
          ${field("LoRA stack", `<input id="img-lora" type="text" placeholder="lora name, strength 0.8" />`)}
          ${field("VAE", `<input id="img-vae" type="text" placeholder="default" />`)}
          ${field("Clip skip", `<input id="img-clipskip" type="number" value="1" />`)}
          ${field("Denoise (img2img)", `<input id="img-denoise" type="number" step="0.05" value="0.65" />`)}
          ${field("Output format", `<select id="img-format"><option>png</option><option>jpg</option><option>webp</option></select>`)}
          <label><input id="img-lowvram" type="checkbox" /> Low-VRAM mode</label>
        </details>
      </div>
    </div>
  `;
}

function autovideoScreen() {
  const plan = state.autoPlan;
  const scenes = (plan?.sections || []).map((scene, index) => `
    <div class="card panel" data-scene="${index}">
      <strong>${scene.id} · ${scene.heading || "Scene"}</strong>
      <label class="field">Narration<textarea data-scene-text="${index}">${scene.text || ""}</textarea></label>
      <label class="field">Visual prompt<textarea data-scene-visual="${index}">${scene.visual_prompt || ""}</textarea></label>
      <div class="row">
        <label class="field">Seconds<input data-scene-duration="${index}" type="number" value="${scene.duration || 4}" /></label>
        <label class="field">On-screen text<input data-scene-onscreen="${index}" type="text" value="${scene.on_screen_text || ""}" /></label>
      </div>
    </div>`).join("");
  return `
    <h1>Auto Video</h1>
    <p class="sub">Enter a topic. Lumen writes the script, makes the scenes, narrates, scores, captions and exports an MP4.</p>
    <div class="grid-2">
      <div class="panel">
        ${field("Topic or subject", `<input id="av-topic" type="text" placeholder="how sourdough bread rises" />`)}
        <div class="row">
          ${field("Length (seconds)", `<input id="av-length" type="number" min="15" max="180" value="30" />`)}
          ${field("Style or tone", `<input id="av-style" type="text" value="clear and cinematic" />`)}
        </div>
        ${field("Aspect ratio", `<select id="av-aspect"><option>16:9</option><option>9:16</option><option>1:1</option></select>`)}
        <div class="row">
          ${field("Voice engine", `<select id="av-voice"><option value="f5-tts">F5-TTS</option><option value="voxcpm2">VoxCPM2</option><option value="qwen3-tts">Qwen3-TTS</option></select>`)}
          ${field("Reference voice", `<select id="av-ref"><option value="current">Newer voice reference (Dec 2)</option><option value="previous">Original voice (Nov 27)</option></select>`)}
        </div>
        <label><input id="av-music" type="checkbox" checked /> Music</label>
        ${field("Music style", `<input id="av-music-style" type="text" value="warm lo-fi bed" />`)}
        <label><input id="av-captions" type="checkbox" checked /> Captions</label>
        <label><input id="av-auto" type="checkbox" /> Fully automatic (skip review)</label>
        <details class="advanced" id="av-advanced">
          <summary>Advanced</summary>
          ${field("Video model", `<select id="av-video-model"><option value="kenburns">Still images with Ken Burns motion</option><option value="wan-2.2-ti2v-5b">Wan 2.2</option><option value="ltx-video-2b">LTX-Video 2B</option><option value="framepack">FramePack</option></select>`)}
          ${field("Image model", `<select id="av-image-model"><option value="flux2-klein">FLUX.2 Klein</option><option value="z-image-turbo">Z-Image Turbo</option><option value="juggernaut-xi">Juggernaut XI</option></select>`)}
          ${field("Scene count", `<input id="av-scenes" type="number" min="2" max="18" value="4" />`)}
          ${field("Resolution", `<select id="av-res"><option>720p</option><option>1080p</option></select>`)}
          ${field("LLM model", `<input id="av-llm" type="text" value="gemma-4-e4b" />`)}
          ${field("Seed", `<input id="av-seed" type="number" value="42" />`)}
          ${field("Caption size", `<input id="av-caption-size" type="number" value="0" placeholder="auto from resolution" />`)}
          <label><input id="av-caption-box" type="checkbox" /> Caption background box</label>
        </details>
        <div class="row" style="margin-top:12px">
          <button class="primary" id="btn-autovideo">Create video</button>
          <button class="ghost" id="btn-autovideo-approve" ${plan ? "" : "disabled"}>Approve script</button>
        </div>
      </div>
      <div>
        <div class="preview" id="av-preview" ${state.autoVideo ? viewAttrs({ path: state.autoVideo }, "autovideo") : ""}>${autoVideoPreview()}</div>
        <div id="av-review" style="margin-top:12px">${scenes || `<p class="muted">The editable script review appears here after the LLM writes the plan.</p>`}</div>
      </div>
    </div>
  `;
}

function videoForm() {
  return `
    <div class="tabs">
      ${["generate", "extend", "upscale", "captions", "timeline"].map((t) => `<button class="tab ${state.videoTab === t ? "active" : ""}" data-video-tab="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}
    </div>
    <div class="grid-2">
      <div>
        <div class="preview" ${state.preview && String(state.preview).endsWith(".mp4") ? viewAttrs({ path: state.preview }, "video") : ""}>${state.preview && String(state.preview).endsWith(".mp4") ? `<img class="thumb" src="${thumbUrl(state.preview)}" alt="Video preview" />` : `<span class="muted">Video preview</span>`}</div>
        <div class="panel" style="margin-top:12px">
          <strong>Timeline</strong>
          <div class="muted">V1 · clip A · clip B · still + Ken Burns</div>
          <div class="muted">A1 · narration</div>
          <div class="muted">A2 · music bed, ducked under voice</div>
          <div class="muted">T1 · captions</div>
        </div>
        <div class="row" style="margin-top:14px">
          <button class="primary" id="btn-generate-video">Generate clip</button>
          <span class="muted mono" id="video-estimate">${state.estimate ? "Estimate " + state.estimate.hms : "Estimate ~6 min"}</span>
        </div>
      </div>
      <div class="panel">
        ${field("Model", `<select id="vid-model">
          <option value="wan-2.2-ti2v-5b">Wan 2.2 TI2V-5B</option>
          <option value="ltx-video-2b">LTX-Video 2B</option>
          <option value="framepack">FramePack</option>
          <option value="ltx-2.5">LTX-2.5</option>
        </select>`)}
        ${field("Mode", `<select id="vid-mode"><option>Image to video</option><option>Text to video</option></select>`)}
        ${field("Start image", `<input id="vid-image" type="text" placeholder="pick, drop, or Library path" />`)}
        ${field("Prompt", `<textarea id="vid-prompt">a lantern glowing in a pine forest, slow camera push</textarea>`)}
        <div class="row">
          ${field("Length (s)", `<input id="vid-length" type="number" value="2" />`)}
          ${field("Frames", `<input id="vid-frames" type="number" value="49" />`)}
        </div>
        ${field("Seed", `<input id="vid-seed" type="number" value="-1" />`)}
        <details class="advanced" id="vid-advanced" ${advancedOpen("video") ? "open" : ""}>
          <summary>Advanced</summary>
          ${field("FPS", `<input id="vid-fps" type="number" value="16" />`)}
          ${field("Steps", `<input id="vid-steps" type="number" value="20" />`)}
          ${field("CFG", `<input id="vid-cfg" type="number" value="5" />`)}
          ${field("Sampler / shift", `<input id="vid-shift" type="text" value="euler / 5" />`)}
          ${field("Negative prompt", `<input id="vid-neg" type="text" />`)}
          ${field("FramePack sections", `<input id="vid-sections" type="number" value="6" />`)}
          <label><input id="vid-audio" type="checkbox" /> LTX-2.5 audio</label>
          ${field("Codec", `<select id="vid-codec"><option>h264</option><option>hevc</option><option>webm</option></select>`)}
        </details>
      </div>
    </div>
  `;
}

function musicForm() {
  const takes = (state.assets || []).filter((a) => a.kind === "music" || a.kind === "audio" || a.kind === "voice").slice(0, 4);
  return `
    <div class="tabs">
      ${["songs", "instrumental", "sfx", "voice", "transcribe", "edit"].map((t) => `<button class="tab ${state.musicTab === t ? "active" : ""}" data-music-tab="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}
    </div>
    <div class="panel">
      <div class="row">
        ${field("Model", `<select id="mus-model">
          <option value="ace-step-1.5-turbo">ACE-Step 1.5 turbo</option>
          <option value="stable-audio-open">Stable Audio Open</option>
          <option value="f5-tts">F5-TTS</option>
          <option value="voxcpm2">VoxCPM2</option>
          <option value="qwen3-tts">Qwen3-TTS</option>
        </select>`)}
        ${field("Length", `<input id="mus-length" type="number" value="60" />`)}
        ${field("Takes", `<input id="mus-takes" type="number" min="1" max="4" value="3" />`)}
      </div>
      <div class="chips" id="mus-styles">
        ${["Lo-fi", "Ambient", "Cinematic", "Synthwave", "Jazz", "Custom"].map((s, i) => `<button class="chip ${i === 0 ? "active" : ""}" data-style="${s}">${s}</button>`).join("")}
      </div>
      ${field("Description", `<input id="mus-desc" type="text" value="warm lo-fi beat with soft piano and rain" />`)}
      <div class="row">
        <label><input type="radio" name="vox" id="mus-vocals" checked /> Vocals</label>
        <label><input type="radio" name="vox" id="mus-inst" /> Instrumental</label>
        <button class="ghost" id="btn-write-lyrics">Write lyrics</button>
      </div>
      ${field("Lyrics", `<textarea id="mus-lyrics">[verse]\nrain on the cabin roof\n[chorus]\nhold the quiet light</textarea>`)}
      <details class="advanced" id="mus-advanced" ${advancedOpen("music") ? "open" : ""}>
        <summary>Advanced</summary>
        ${field("BPM", `<input id="mus-bpm" type="number" value="84" />`)}
        ${field("Key", `<input id="mus-key" type="text" value="C minor" />`)}
        ${field("Time signature", `<input id="mus-sig" type="text" value="4/4" />`)}
        ${field("Language", `<input id="mus-lang" type="text" value="en" />`)}
        ${field("Sampler / steps / CFG", `<input id="mus-sampler" type="text" value="euler / 8 / 1.0" />`)}
        ${field("Seed", `<input id="mus-seed" type="number" value="-1" />`)}
        ${field("Voice reference", `<select id="mus-ref">
          <option value="current">Newer voice reference (Dec 2)</option>
          <option value="previous">Original voice (Nov 27)</option>
        </select>`)}
        ${field("Loudness LUFS", `<input id="mus-lufs" type="number" value="${state.settings.loudness_lufs ?? -14}" />`)}
        <label><input id="mus-normalize" type="checkbox" ${state.settings.normalize_audio !== false ? "checked" : ""} /> Normalize loudness to -14 LUFS, true peak -1 dBTP</label>
      </details>
      <div class="row">
        <button class="primary" id="btn-make-music">Make music</button>
        <button class="ghost" id="btn-voice">Generate voice-over</button>
        <button class="ghost" id="btn-transcribe">Transcribe</button>
        <span class="muted mono" id="music-estimate">${state.estimate ? "Estimate " + state.estimate.hms : "Estimate ~1 min 30 s for 3 takes"}</span>
      </div>
    </div>
    <div style="margin-top:16px">
      ${takes.map((t, i) => `<div class="card panel" ${viewAttrs(t, "music")}><strong>Take ${i + 1}</strong>
        ${thumbTag(t)}
        <div class="muted">${t.prompt || t.path}</div></div>`).join("") || `<p class="muted">Takes appear here after a job finishes.</p>`}
    </div>
  `;
}

function modelsScreen() {
  const rows = (state.models || []).map((m) => `
    <tr data-model="${m.id}" class="${state.selectedModel && state.selectedModel.id === m.id ? "selected" : ""}">
      <td>${m.name}</td><td>${m.type}</td><td>${m.size_gb ?? "—"} GB</td>
      <td>${m.drive || ""}</td><td>~${m.vram_gb ?? "?"} GB</td>
      <td class="${m.status === "ready" ? "ok" : "warn"}">${m.status}</td>
    </tr>`).join("");
  const sel = state.selectedModel;
  const storage = (state.storage || []).map((s) => `${s.drive || s.path} ${s.free_gb} GB free`).join(" · ");
  return `
    <div class="row" style="justify-content:space-between">
      <h1>Models</h1>
      <div class="row">
        <button class="primary" id="btn-add-model">Add model</button>
        <button class="ghost" id="btn-scan">Scan folders</button>
        <button class="ghost" id="btn-storage">Storage folders</button>
      </div>
    </div>
    <div class="row">
      <select id="model-filter"><option value="all">All</option><option value="images">Images</option><option value="video">Video</option><option value="music">Music</option><option value="voice">Voice</option></select>
      <input id="model-search" type="search" placeholder="Search" />
    </div>
    <div class="card" style="margin-top:12px; overflow:auto">
      <table>
        <thead><tr><th>Name</th><th>Type</th><th>Size</th><th>Drive</th><th>VRAM</th><th>Status</th></tr></thead>
        <tbody id="model-rows">${rows}</tbody>
      </table>
    </div>
    <div class="panel" style="margin-top:12px" id="model-detail">
      ${sel ? `<strong>${sel.name}</strong>
        <p class="muted">${sel.path}</p>
        <p>Needs: ${(sel.companions || []).join(", ") || "none listed"}</p>
        <p>SHA-256 ${sel.sha256 ? "recorded" : "pending"} · Avg ${sel.avg_seconds ? hms(sel.avg_seconds) : "—"}</p>
        <div class="row">
          <button class="ghost" id="btn-move">Move to…</button>
          <button class="ghost" id="btn-unlink">Unlink</button>
          <button class="danger" id="btn-delete">Delete file…</button>
          <button class="ghost" id="btn-verify">Verify hash</button>
        </div>` : `<span class="muted">Select a model to see path, hash, companions and actions.</span>`}
    </div>
    <p class="muted">Storage: ${storage || "Add folders in Settings. Models can live on any drive."}</p>
  `;
}

function queueScreen() {
  const jobs = state.jobs || [];
  const gpu = state.gpu || {};
  const items = jobs.map((j) => {
    if (j.status === "running" || j.status === "paused") {
      return `<div class="card panel"><strong>${j.title}</strong>
        <div class="mono">${jobProgressLabel(j)} · ${hms(j.elapsed_seconds)} / ~${hms(j.estimate_seconds)} · ${jobEtaLabel(j)}</div>
        <div class="bar ${j.stage === "finishing" ? "indeterminate" : ""}"><div style="width:${j.stage === "finishing" ? "100" : Math.round((j.progress || 0) * 100)}%"></div></div>
        <button class="ghost" data-cancel="${j.id}">Cancel</button></div>`;
    }
    if (j.status === "queued") {
      return `<div class="card panel"><strong>${j.title}</strong><div class="muted">queued · est. ~${hms(j.estimate_seconds)}</div>
        <button class="ghost" data-cancel="${j.id}">Cancel</button></div>`;
    }
    const output = (j.output_paths || [])[0];
    return `<div class="card panel" ${output ? viewAttrs({ path: output }, "queue") : ""}><strong>${j.status} · ${j.title}</strong>
      <div class="muted">took ${hms(j.elapsed_seconds)} (est. ${hms(j.estimate_seconds)})</div>
      ${output ? thumbTag({ path: output }) : ""}
      ${j.status !== "done" ? `<button class="ghost" data-retry="${j.id}">Retry</button>` : ""}</div>`;
  }).join("");
  return `
    <div class="row" style="justify-content:space-between">
      <h1>Queue &amp; Logs</h1>
      <button class="ghost" id="btn-pause">${state.queue.paused ? "Resume queue" : "Pause queue"}</button>
    </div>
    <div id="job-list">${items || `<p class="muted">No jobs yet.</p>`}</div>
    <p class="mono muted">GPU ${gpu.vram_used_gb ?? "—"}/${gpu.vram_total_gb ?? "—"} GB · Load ${gpu.load_percent ?? "—"}% · ${gpu.temperature_c ?? "—"} C · ${gpu.power_w ?? "—"} W · RAM ${gpu.ram_used_gb ?? "—"}/${gpu.ram_total_gb ?? "—"}</p>
    ${logsBlock()}
  `;
}

function logsBlock() {
  const sources = ["all", "app", "comfy", "tts", "whisper", "ffmpeg", "gpu"];
  const lines = (state.logs || []).map((ln) => `<div><span class="muted">${ln.local_time}</span> <span class="src">${ln.source}</span> ${ln.message}</div>`).join("");
  return `
    <div class="row">
      <strong>Live log</strong>
      ${sources.map((s) => `<button class="chip ${state.logSource === s ? "active" : ""}" data-log-source="${s}">${s}</button>`).join("")}
      <button class="ghost" id="btn-export-logs">Export</button>
    </div>
    <div class="log" id="live-log">${lines}</div>
  `;
}

function settingsScreen() {
  const s = state.settings || {};
  const keys = [
    ["comfyui_url", "ComfyUI URL"],
    ["comfyui_root", "ComfyUI folder"],
    ["extra_model_paths", "extra_model_paths.yaml"],
    ["lmstudio_url", "LM Studio URL"],
    ["ffmpeg_path", "ffmpeg"],
    ["ffprobe_path", "ffprobe"],
    ["blender_path", "Blender"],
    ["f5_tts_venv", "F5-TTS venv"],
    ["voxcpm2_venv", "VoxCPM2 venv"],
    ["qwen3_tts_venv", "Qwen3-TTS venv"],
    ["whisper_venv", "whisper venv"],
    ["output_dir", "Output folder"],
    ["managed_models_dir", "Managed models folder"],
    ["nvidia_smi", "nvidia-smi"],
    ["user_name", "Display name"],
  ];
  return `
    <h1>Settings</h1>
    <p class="sub">Every engine path is configurable. Suggested CUBE-ALIEN locations are hints only.</p>
    <div class="panel">
      ${field("Theme", `<select id="set-theme"><option value="dark">Dark</option><option value="light">Light</option><option value="system">Follow Windows</option></select>`)}
      ${keys.map(([key, label]) => field(label, `<input data-setting="${key}" type="text" value="${s[key] ?? ""}" />`)).join("")}
      <label><input id="set-mock" type="checkbox" ${s.mock_engines ? "checked" : ""} /> Mock engines (no GPU)</label>
      <label><input id="set-lowvram" type="checkbox" ${s.low_vram ? "checked" : ""} /> Low-VRAM mode</label>
      <label><input id="set-warm" type="checkbox" ${s.keep_warm ? "checked" : ""} /> Keep models warm between jobs</label>
      <label><input id="set-normalize" type="checkbox" ${s.normalize_audio !== false ? "checked" : ""} /> Normalize music and voice to -14 LUFS, true peak -1 dBTP</label>
      <div class="row" style="margin-top:12px">
        <button class="primary" id="btn-save-settings">Save settings</button>
        <button class="ghost" id="btn-start-comfy">Start ComfyUI</button>
      </div>
      <p class="muted">About ${state.about.name || "Lumen Studio"} ${state.about.version || ""}</p>
    </div>
  `;
}

function projectsScreen() {
  return `<h1>Projects</h1><div class="grid-3">${(state.projects || []).map((p) => {
    const asset = (p.assets && p.assets[0]) || null;
    return `<div class="card panel" ${asset ? viewAttrs(asset, "projects") : ""}>
      <strong>${p.name}</strong><div class="muted">${p.kind} · ${p.asset_count || 0} assets</div>
      ${asset ? thumbTag(asset) : ""}
    </div>`;
  }).join("")}</div>`;
}

function libraryScreen() {
  return `<h1>Library</h1>
    <input id="lib-search" type="search" placeholder="Search prompt, model, path" />
    <div class="grid-3" style="margin-top:12px">${(state.assets || []).map((a) => `
      <div class="card panel" ${viewAttrs(a, "library")}><div class="muted">${assetKind(a)} · ${a.model || ""}</div>
      <div>${assetLabel(a)}</div>
      ${thumbTag(a)}
      <button class="ghost" data-reuse="${a.id}">Reuse settings</button></div>`).join("")}</div>`;
}

function render() {
  const main = $("#main");
  const map = {
    home: renderHome,
    image: () => `<h1>Image</h1>${imageForm()}`,
    video: () => `<h1>Video</h1>${videoForm()}`,
    autovideo: autovideoScreen,
    music: () => `<h1>Music &amp; Audio</h1>${musicForm()}`,
    models: modelsScreen,
    queue: queueScreen,
    logs: () => `<h1>Logs</h1>${logsBlock()}`,
    settings: settingsScreen,
    projects: projectsScreen,
    library: libraryScreen,
  };
  main.innerHTML = (map[state.screen] || renderHome)();
  bindScreen();
  updateEstimates();
  if (state.screen === "autovideo") syncAutoVideoScreen().then(() => {
    if (state.screen === "autovideo") {
      const preview = $("#av-preview");
      if (preview) preview.innerHTML = autoVideoPreview();
    }
  });
}

function bindScreen() {
  $$("[data-go]").forEach((el) => el.addEventListener("click", () => setScreen(el.dataset.go)));
  $$("[data-image-tab]").forEach((el) => el.addEventListener("click", () => { state.imageTab = el.dataset.imageTab; render(); }));
  $$("[data-video-tab]").forEach((el) => el.addEventListener("click", () => { state.videoTab = el.dataset.videoTab; render(); }));
  $$("[data-music-tab]").forEach((el) => el.addEventListener("click", () => { state.musicTab = el.dataset.musicTab; render(); }));
  $$("[data-preview]").forEach((el) => el.addEventListener("click", () => { state.preview = el.dataset.preview; render(); }));
  $$("[data-log-source]").forEach((el) => el.addEventListener("click", async () => {
    state.logSource = el.dataset.logSource;
    await refreshLogs();
    render();
  }));
  $$("[data-cancel]").forEach((el) => el.addEventListener("click", async () => {
    await api(`/api/jobs/${el.dataset.cancel}/cancel`, { method: "POST" });
    await refreshJobs();
    render();
  }));
  $$("[data-retry]").forEach((el) => el.addEventListener("click", async () => {
    await api(`/api/jobs/${el.dataset.retry}/retry`, { method: "POST" });
    await refreshJobs();
  }));
  $$("#model-rows tr").forEach((row) => row.addEventListener("click", () => {
    state.selectedModel = state.models.find((m) => String(m.id) === row.dataset.model);
    render();
  }));
  const genImg = $("#btn-generate-image");
  if (genImg) genImg.addEventListener("click", generateImage);
  const genVid = $("#btn-generate-video");
  if (genVid) genVid.addEventListener("click", generateVideo);
  $("#btn-autovideo")?.addEventListener("click", startAutoVideo);
  $("#btn-autovideo-approve")?.addEventListener("click", approveAutoVideo);
  const make = $("#btn-make-music");
  if (make) make.addEventListener("click", makeMusic);
  const voice = $("#btn-voice");
  if (voice) voice.addEventListener("click", makeVoice);
  const tr = $("#btn-transcribe");
  if (tr) tr.addEventListener("click", transcribe);
  const ai = $("#btn-ai-help");
  if (ai) ai.addEventListener("click", aiHelp);
  const lyrics = $("#btn-write-lyrics");
  if (lyrics) lyrics.addEventListener("click", writeLyrics);
  const adv = $("#img-advanced");
  if (adv) adv.addEventListener("toggle", () => rememberAdvanced("image", adv.open));
  $("#btn-add-model")?.addEventListener("click", addModelPrompt);
  $("#btn-scan")?.addEventListener("click", scanModels);
  $("#btn-storage")?.addEventListener("click", addStoragePrompt);
  $("#btn-unlink")?.addEventListener("click", unlinkModel);
  $("#btn-delete")?.addEventListener("click", deleteModel);
  $("#btn-move")?.addEventListener("click", moveModel);
  $("#btn-verify")?.addEventListener("click", verifyModel);
  $("#btn-pause")?.addEventListener("click", togglePause);
  $("#btn-export-logs")?.addEventListener("click", exportLogs);
  $("#btn-save-settings")?.addEventListener("click", saveSettings);
  bindViewerCards();
  $$("[data-reuse]").forEach((btn) => btn.addEventListener("click", (e) => {
    e.stopPropagation();
    reuseAsset(Number(btn.dataset.reuse));
  }));
  $("#btn-start-comfy")?.addEventListener("click", async () => {
    try {
      await api("/api/comfy/start", { method: "POST", body: "{}" });
      alert("ComfyUI start requested.");
    } catch (err) {
      alert(String(err.message || err));
    }
  });
  $("#model-filter")?.addEventListener("change", refreshModels);
  $("#model-search")?.addEventListener("input", refreshModels);
  $("#lib-search")?.addEventListener("input", async (e) => {
    const data = await api(`/api/library?search=${encodeURIComponent(e.target.value)}`);
    state.assets = data.assets;
    render();
  });
  $$("#img-size .chip").forEach((chip) => chip.addEventListener("click", () => {
    $$("#img-size .chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    updateEstimates();
  }));
  ["img-model", "img-steps", "img-count", "vid-model", "mus-model", "mus-length", "mus-takes"].forEach((id) => {
    $("#" + id)?.addEventListener("change", updateEstimates);
  });
}

function imageSettings() {
  const chip = $("#img-size .chip.active");
  return {
    model: $("#img-model")?.value,
    prompt: $("#img-prompt")?.value,
    negative: $("#img-negative")?.value,
    width: Number(chip?.dataset.w || 1024),
    height: Number(chip?.dataset.h || 1024),
    seed: Number($("#img-seed")?.value || -1),
    count: Number($("#img-count")?.value || 1),
    steps: Number($("#img-steps")?.value || 4),
    guidance: Number($("#img-guidance")?.value || 1),
    sampler: $("#img-sampler")?.value,
    scheduler: $("#img-scheduler")?.value,
    lora: $("#img-lora")?.value,
    low_vram: $("#img-lowvram")?.checked,
  };
}

async function generateImage() {
  const body = imageSettings();
  if (state.imageTab === "upscale") {
    await api("/api/generate/upscale", { method: "POST", body: JSON.stringify({ ...body, scale: 2 }) });
  } else {
    await api("/api/generate/image", { method: "POST", body: JSON.stringify(body) });
  }
  setScreen("queue");
}

function autoVideoSettings() {
  return {
    topic: $("#av-topic")?.value,
    length_seconds: Number($("#av-length")?.value || 30),
    style: $("#av-style")?.value,
    aspect: $("#av-aspect")?.value,
    voice_engine: $("#av-voice")?.value,
    voice_ref: $("#av-ref")?.value,
    music: $("#av-music")?.checked,
    music_style: $("#av-music-style")?.value,
    captions: $("#av-captions")?.checked,
    fully_automatic: $("#av-auto")?.checked,
    video_model: $("#av-video-model")?.value,
    image_model: $("#av-image-model")?.value,
    scene_count: Number($("#av-scenes")?.value || 4),
    resolution: $("#av-res")?.value,
    llm_model: $("#av-llm")?.value,
    seed: Number($("#av-seed")?.value || 42),
    caption_size: Number($("#av-caption-size")?.value || 0),
    caption_box: $("#av-caption-box")?.checked,
  };
}

function latestAutoVideoJob() {
  const jobs = (state.jobs || []).filter((job) => job.kind === "autovideo" && !job.parent_id);
  return jobs.length ? jobs[jobs.length - 1] : null;
}

function autoVideoPreview() {
  const job = latestAutoVideoJob();
  if (state.autoVideo) return `<img class="thumb" src="${thumbUrl(state.autoVideo)}" alt="Auto Video preview" />`;
  if (job && ["running", "queued", "review"].includes(job.status)) {
    const pct = Math.round((job.progress || 0) * 100);
    return `<span class="muted">${job.title}<br>${job.stage_message || job.status} · ${pct}% · ${hms(job.elapsed_seconds)} elapsed</span>`;
  }
  return `<span class="muted">Finished video appears here</span>`;
}

async function syncAutoVideoScreen() {
  const job = latestAutoVideoJob();
  if (!job) return;
  state.autoJob = job.id;
  try {
    const data = await api(`/api/autovideo/${job.id}`);
    if (data.plan) state.autoPlan = data.plan;
    const video = (data.job.output_paths || []).find((path) => String(path).endsWith(".mp4"));
    if (video) state.autoVideo = video;
  } catch (err) {
    console.warn(err);
  }
}

async function startAutoVideo() {
  const job = await api("/api/autovideo/start", { method: "POST", body: JSON.stringify(autoVideoSettings()) });
  state.autoJob = job.id;
  setScreen("queue");
  pollAutoVideo(job.id);
}

async function pollAutoVideo(jobId) {
  for (let i = 0; i < 80; i++) {
    const data = await api(`/api/autovideo/${jobId}`);
    if (data.plan) state.autoPlan = data.plan;
    const video = (data.job.output_paths || []).find((path) => String(path).endsWith(".mp4"));
    if (video) state.autoVideo = video;
    if (data.job.status === "review") {
      setScreen("autovideo");
      return;
    }
    if (["done", "failed", "cancelled"].includes(data.job.status)) {
      if (state.screen === "autovideo") render();
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
}

async function approveAutoVideo() {
  if (!state.autoJob || !state.autoPlan) return;
  const sections = state.autoPlan.sections.map((scene, index) => ({
    ...scene,
    text: document.querySelector(`[data-scene-text="${index}"]`)?.value || scene.text,
    visual_prompt: document.querySelector(`[data-scene-visual="${index}"]`)?.value || scene.visual_prompt,
    duration: Number(document.querySelector(`[data-scene-duration="${index}"]`)?.value || scene.duration),
    on_screen_text: document.querySelector(`[data-scene-onscreen="${index}"]`)?.value || scene.on_screen_text,
  }));
  await api(`/api/autovideo/${state.autoJob}/approve`, { method: "POST", body: JSON.stringify({ plan: { ...state.autoPlan, sections } }) });
  setScreen("queue");
  pollAutoVideo(state.autoJob);
}

async function generateVideo() {
  await api("/api/generate/video", {
    method: "POST",
    body: JSON.stringify({
      model: $("#vid-model")?.value,
      prompt: $("#vid-prompt")?.value,
      length: Number($("#vid-length")?.value || 2),
      frames: Number($("#vid-frames")?.value || 49),
      seed: Number($("#vid-seed")?.value || -1),
      width: 832,
      height: 480,
      steps: Number($("#vid-steps")?.value || 20),
    }),
  });
  setScreen("queue");
}

async function makeMusic() {
  const model = $("#mus-model")?.value;
  const payload = {
    model,
    length: Number($("#mus-length")?.value || 60),
    takes: Number($("#mus-takes")?.value || 1),
    description: $("#mus-desc")?.value,
    lyrics: $("#mus-lyrics")?.value,
    prompt: $("#mus-desc")?.value,
    normalize_audio: $("#mus-normalize") ? $("#mus-normalize").checked : state.settings.normalize_audio !== false,
  };
  if (["f5-tts", "voxcpm2", "qwen3-tts"].includes(model) || state.musicTab === "voice") {
    await api("/api/generate/voice", { method: "POST", body: JSON.stringify({ ...payload, engine: model, text: payload.lyrics }) });
  } else {
    await api("/api/generate/music", { method: "POST", body: JSON.stringify(payload) });
  }
  setScreen("queue");
}

async function makeVoice() {
  await api("/api/generate/voice", {
    method: "POST",
    body: JSON.stringify({ engine: "f5-tts", model: "f5-tts", text: $("#mus-lyrics")?.value || "Hello from Lumen Studio", length: 8, voice_ref: $("#mus-ref")?.value || "current" }),
  });
  setScreen("queue");
}

async function transcribe() {
  await api("/api/generate/transcribe", { method: "POST", body: JSON.stringify({ path: "", model: "whisper-small" }) });
  setScreen("queue");
}

async function aiHelp() {
  const result = await api("/api/assistant", { method: "POST", body: JSON.stringify({ task: "prompt", text: $("#img-prompt")?.value || "" }) });
  if ($("#img-prompt")) $("#img-prompt").value = result.text;
}

async function writeLyrics() {
  const result = await api("/api/assistant", { method: "POST", body: JSON.stringify({ task: "lyrics", text: $("#mus-desc")?.value || "" }) });
  if ($("#mus-lyrics")) $("#mus-lyrics").value = result.text;
}

async function addModelPrompt() {
  const path = prompt("Full path to a model file on any drive:");
  if (!path) return;
  await api("/api/models/add", { method: "POST", body: JSON.stringify({ path }) });
  await refreshModels();
  render();
}

async function scanModels() {
  await api("/api/models/scan", { method: "POST", body: JSON.stringify({}) });
  await refreshModels();
  render();
}

async function addStoragePrompt() {
  const path = prompt("Storage folder on any drive:");
  if (!path) return;
  await api("/api/models/storage", { method: "POST", body: JSON.stringify({ path }) });
  await refreshModels();
  render();
}

function confirmModal(title, body) {
  return new Promise((resolve) => {
    $("#modal").classList.remove("hidden");
    $("#modal-title").textContent = title;
    $("#modal-body").textContent = body;
    const done = (value) => {
      $("#modal").classList.add("hidden");
      resolve(value);
    };
    $("#modal-ok").onclick = () => done(true);
    $("#modal-cancel").onclick = () => done(false);
  });
}

async function unlinkModel() {
  if (!state.selectedModel) return;
  await api(`/api/models/${state.selectedModel.id}/unlink`, { method: "POST" });
  state.selectedModel = null;
  await refreshModels();
  render();
}

async function deleteModel() {
  if (!state.selectedModel) return;
  const ok = await confirmModal("Delete file", `Move ${state.selectedModel.path} to the Recycle Bin? Size ${state.selectedModel.size_gb} GB.`);
  if (!ok) return;
  await api(`/api/models/${state.selectedModel.id}/delete`, { method: "POST", body: JSON.stringify({ confirm: true }) });
  state.selectedModel = null;
  await refreshModels();
  render();
}

async function moveModel() {
  if (!state.selectedModel) return;
  const target = prompt("Move to folder:");
  if (!target) return;
  await api(`/api/models/${state.selectedModel.id}/move`, { method: "POST", body: JSON.stringify({ target }) });
  await refreshModels();
  render();
}

async function verifyModel() {
  if (!state.selectedModel) return;
  await api(`/api/models/${state.selectedModel.id}/verify`, { method: "POST" });
  await refreshModels();
}

async function togglePause() {
  if (state.queue.paused) await api("/api/queue/resume", { method: "POST" });
  else await api("/api/queue/pause", { method: "POST" });
  await refreshJobs();
  render();
}

async function exportLogs() {
  const text = await api(`/api/logs/export?source=${state.logSource}`);
  const blob = new Blob([text], { type: "text/plain" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "lumen-studio.log";
  a.click();
}

async function saveSettings() {
  const values = {};
  $$("[data-setting]").forEach((input) => { values[input.dataset.setting] = input.value; });
  values.theme = $("#set-theme")?.value || "dark";
  values.mock_engines = $("#set-mock")?.checked;
  values.low_vram = $("#set-lowvram")?.checked;
  values.keep_warm = $("#set-warm")?.checked;
  values.normalize_audio = $("#set-normalize")?.checked;
  state.settings = await api("/api/settings", { method: "PUT", body: JSON.stringify({ values }) });
  applyTheme(values.theme);
}

function applyTheme(theme) {
  if (theme === "system") {
    theme = window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  document.documentElement.dataset.theme = theme || "dark";
}

async function updateEstimates() {
  try {
    if (state.screen === "image") {
      state.estimate = await api("/api/estimate", { method: "POST", body: JSON.stringify({ kind: "image", settings: imageSettings() }) });
      if ($("#image-estimate")) $("#image-estimate").textContent = `Estimate ${state.estimate.hms} for ${imageSettings().count} images`;
    } else if (state.screen === "video") {
      state.estimate = await api("/api/estimate", { method: "POST", body: JSON.stringify({ kind: "video", model: $("#vid-model")?.value, settings: { model: $("#vid-model")?.value, frames: 49, steps: 20, width: 832, height: 480 } }) });
      if ($("#video-estimate")) $("#video-estimate").textContent = `Estimate ${state.estimate.hms}`;
    } else if (state.screen === "music") {
      state.estimate = await api("/api/estimate", { method: "POST", body: JSON.stringify({ kind: "music", settings: { model: $("#mus-model")?.value, length: Number($("#mus-length")?.value || 60), takes: Number($("#mus-takes")?.value || 1) } }) });
      if ($("#music-estimate")) $("#music-estimate").textContent = `Estimate ${state.estimate.hms}`;
    }
  } catch (err) {
    console.warn(err);
  }
}

async function refreshModels() {
  const type = $("#model-filter")?.value;
  const search = $("#model-search")?.value;
  const q = new URLSearchParams();
  if (type) q.set("type", type);
  if (search) q.set("search", search);
  const data = await api(`/api/models?${q.toString()}`);
  state.models = data.models;
  state.storage = data.storage;
}

async function refreshJobs() {
  const data = await api("/api/jobs");
  state.queue = data;
  state.jobs = data.jobs || [];
  $("#queue-badge").textContent = String((data.queued_count || 0) + (data.running ? 1 : 0));
  updateStatus(data);
}

async function refreshLogs() {
  const data = await api(`/api/logs?source=${state.logSource}`);
  state.logs = data.lines || [];
}

function jobProgressLabel(job) {
  if (job?.stage === "finishing") return `Finishing ${hms(job.finishing_seconds || 0)}`;
  if (job?.stage_message) return `${Math.round((job.progress || 0) * 100)}% · ${job.stage_message}`;
  return `${Math.round((job?.progress || 0) * 100)}%`;
}

function jobEtaLabel(job) {
  if (job?.stage === "finishing") return `finishing ${hms(job.finishing_seconds || 0)}`;
  return `~${hms(job?.remaining_seconds)} left`;
}

function updateStatus(queue) {
  const running = queue.running;
  if (!running) {
    $("#status-title").textContent = "Idle";
    $("#status-bar").style.width = "0%";
    $("#status-bar").parentElement?.classList.remove("indeterminate");
    $("#status-pct").textContent = "0%";
    $("#status-elapsed").textContent = "00:00 elapsed";
    $("#status-eta").textContent = "— left";
    return;
  }
  $("#status-title").textContent = running.stage === "finishing" ? `${running.title} · finishing` : running.title;
  const finishing = running.stage === "finishing";
  const pct = finishing ? 100 : Math.round((running.progress || 0) * 100);
  $("#status-bar").style.width = pct + "%";
  $("#status-bar").parentElement?.classList.toggle("indeterminate", finishing);
  $("#status-pct").textContent = finishing ? "Finishing" : pct + "%";
  $("#status-elapsed").textContent = `${hms(running.elapsed_seconds)} elapsed`;
  $("#status-eta").textContent = jobEtaLabel(running);
}

function updateGpu(gpu) {
  state.gpu = gpu || {};
  const text = gpu?.available ? `GPU ${gpu.vram_used_gb} / ${gpu.vram_total_gb} GB` : "GPU n/a";
  $("#top-gpu").textContent = text;
  $("#status-gpu").textContent = text;
}

async function refreshAll() {
  state.about = await api("/api/about");
  state.settings = await api("/api/settings");
  $("#app-version").textContent = state.about.version;
  $("#side-version").textContent = state.about.version;
  applyTheme(state.settings.theme || "dark");
  state.dashboard = await api("/api/dashboard");
  state.projects = (await api("/api/projects")).projects;
  state.assets = (await api("/api/library")).assets;
  await refreshModels();
  await refreshJobs();
  await refreshLogs();
  updateGpu(await api("/api/gpu"));
  const doneImages = state.assets.filter((a) => a.kind === "image").map((a) => a.path);
  if (doneImages.length) {
    state.filmstrip = doneImages.slice(0, 12);
    state.preview = state.preview || doneImages[0];
  }
}

function bindChrome() {
  $$(".nav").forEach((btn) => btn.addEventListener("click", () => setScreen(btn.dataset.screen)));
  $("#status-strip").addEventListener("click", () => setScreen("queue"));
  $("#global-search").addEventListener("focus", () => openPalette());
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openPalette();
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      if (state.screen === "image") generateImage();
      if (state.screen === "video") generateVideo();
      if (state.screen === "music") makeMusic();
    }
    if (e.key === "Escape") {
      $("#palette").classList.add("hidden");
      $("#modal").classList.add("hidden");
      closeViewer();
    }
    if (!$("#viewer").classList.contains("hidden") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
      e.preventDefault();
      stepViewer(e.key === "ArrowRight" ? 1 : -1);
    }
    if (!$("#viewer").classList.contains("hidden") && e.key === " " && viewerState.kind === "video") {
      const video = $("#viewer-video");
      if (video) {
        e.preventDefault();
        video.paused ? video.play() : video.pause();
      }
    }
  });
}

function paletteItems() {
  const screens = [
    ["Home", "screen", "home"], ["Image", "screen", "image"], ["Video", "screen", "video"],
    ["Auto Video", "screen", "autovideo"],
    ["Music & Audio", "screen", "music"], ["Models", "screen", "models"], ["Queue & Logs", "screen", "queue"],
    ["Settings", "screen", "settings"], ["Library", "screen", "library"], ["Projects", "screen", "projects"],
  ];
  const models = (state.models || []).map((m) => [m.name, "model", String(m.id)]);
  const projects = (state.projects || []).map((p) => [p.name, "project", String(p.id)]);
  return [...screens, ...models, ...projects];
}

function jumpPalette(kind, target) {
  $("#palette").classList.add("hidden");
  if (kind === "model") {
    state.selectedModel = (state.models || []).find((m) => String(m.id) === String(target)) || null;
    setScreen("models");
    return;
  }
  if (kind === "project") {
    setScreen("projects");
    return;
  }
  setScreen(target);
}

function openPalette() {
  $("#palette").classList.remove("hidden");
  const input = $("#palette-input");
  input.value = "";
  input.focus();
  let highlight = 0;
  const draw = () => {
    const q = input.value.toLowerCase();
    const items = paletteItems().filter(([label]) => label.toLowerCase().includes(q));
    if (highlight >= items.length) highlight = Math.max(0, items.length - 1);
    $("#palette-list").innerHTML = items.map(([label, kind, target], index) =>
      `<button data-kind="${kind}" data-jump="${target}" class="${index === highlight ? "active" : ""}">${label}</button>`
    ).join("");
    $$("#palette-list button").forEach((btn, index) => btn.addEventListener("click", () => {
      highlight = index;
      jumpPalette(btn.dataset.kind, btn.dataset.jump);
    }));
  };
  input.oninput = () => { highlight = 0; draw(); };
  input.onkeydown = (e) => {
    const buttons = $$("#palette-list button");
    if (e.key === "ArrowDown") {
      e.preventDefault();
      highlight = Math.min(buttons.length - 1, highlight + 1);
      draw();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      highlight = Math.max(0, highlight - 1);
      draw();
    } else if (e.key === "Enter") {
      e.preventDefault();
      const btn = buttons[highlight] || buttons[0];
      if (btn) jumpPalette(btn.dataset.kind, btn.dataset.jump);
    }
  };
  draw();
}

function connectEvents() {
  const src = new EventSource("/api/events");
  src.onmessage = async (ev) => {
    const data = JSON.parse(ev.data);
    if (data.type === "tick") {
      state.queue = data.queue;
      state.jobs = data.queue.jobs || [];
      updateStatus(data.queue);
      updateGpu(data.gpu);
      $("#queue-badge").textContent = String((data.queue.queued_count || 0) + (data.queue.running ? 1 : 0));
      if (state.screen === "autovideo") {
        syncAutoVideoScreen().then(() => {
          const preview = $("#av-preview");
          if (preview) preview.innerHTML = autoVideoPreview();
        });
      }
      if (state.screen === "queue" || state.screen === "logs") {
        await refreshLogs();
        if (state.screen === "queue") render();
        else $("#live-log") && ($("#live-log").innerHTML = (state.logs || []).map((ln) => `<div><span class="muted">${ln.local_time}</span> <span class="src">${ln.source}</span> ${ln.message}</div>`).join(""));
      }
      const finished = (state.jobs || []).filter((j) => j.status === "done");
      if (finished.length) {
        state.assets = (await api("/api/library")).assets;
        const images = state.assets.filter((a) => a.kind === "image").map((a) => a.path);
        if (images.length) {
          state.filmstrip = images.slice(0, 12);
          state.preview = images[0];
        }
      }
    }
    if (data.type === "log") {
      state.logs.push(data.line);
    }
  };
}

const viewerState = { items: [], index: 0, kind: "image", zoom: "fit", scale: 1, x: 0, y: 0 };

function viewerItems(listName) {
  if (listName === "queue") {
    return (state.jobs || []).filter((j) => j.status === "done" && (j.output_paths || [])[0]).map((j) => ({
      path: j.output_paths[0],
      prompt: j.title,
      model: j.model,
      kind: j.kind,
      elapsed_seconds: j.elapsed_seconds,
      settings: j.settings || {},
    }));
  }
  if (listName === "home") {
    const recent = state.dashboard?.recent_assets || state.assets || [];
    const projectAssets = (state.projects || []).flatMap((p) => p.assets || []);
    const seen = new Set();
    return [...recent, ...projectAssets].filter((asset) => {
      if (!asset?.path || seen.has(asset.path)) return false;
      seen.add(asset.path);
      return true;
    });
  }
  if (listName === "projects") return (state.projects || []).flatMap((p) => p.assets || []);
  if (listName === "image") return (state.assets || []).filter((a) => assetKind(a) === "image");
  if (listName === "video") return (state.assets || []).filter((a) => assetKind(a) === "video");
  if (listName === "music") return (state.assets || []).filter((a) => ["audio", "music", "voice"].includes(assetKind(a)) || ["music", "voice", "audio"].includes(a.kind));
  if (listName === "autovideo") return (state.assets || []).filter((a) => String(a.path || "").includes("autovideo") || assetKind(a) === "video");
  return state.assets || [];
}

function bindViewerCards() {
  $$("[data-view]").forEach((el) => el.addEventListener("click", (e) => {
    if (e.target.closest("button, a, input, textarea, select")) return;
    openViewer(decodeURIComponent(el.dataset.view), el.dataset.viewList || "library");
  }));
}

function closeViewer() {
  const viewer = $("#viewer");
  if (!viewer) return;
  viewer.classList.add("hidden");
  $("#viewer-stage").innerHTML = "";
}

function stepViewer(delta) {
  if (!viewerState.items.length) return;
  viewerState.index = (viewerState.index + delta + viewerState.items.length) % viewerState.items.length;
  showViewerItem();
}

async function openViewer(path, listName) {
  const items = viewerItems(listName);
  const index = Math.max(0, items.findIndex((item) => item.path === path));
  viewerState.items = items.length ? items : [{ path }];
  viewerState.index = index >= 0 ? index : 0;
  if (!items.find((item) => item.path === path)) viewerState.items = [{ path }, ...viewerState.items];
  $("#viewer").classList.remove("hidden");
  await showViewerItem();
}

async function showViewerItem() {
  const item = viewerState.items[viewerState.index] || {};
  const path = item.path;
  const kind = assetKind(item);
  viewerState.kind = kind;
  viewerState.zoom = "fit";
  viewerState.scale = 1;
  viewerState.x = 0;
  viewerState.y = 0;
  $("#viewer-title").textContent = item.prompt || path.split(/[\\/]/).pop();
  const settings = typeof item.settings === "string" ? JSON.parse(item.settings || "{}") : (item.settings || {});
  $("#viewer-meta").textContent = [
    item.prompt || settings.prompt || "",
    item.model || settings.model || "",
    item.seed != null ? `seed ${item.seed}` : "",
    settings.width && settings.height ? `${settings.width}×${settings.height}` : "",
    item.elapsed_seconds ? `${Number(item.elapsed_seconds).toFixed(1)} s` : "",
    path,
  ].filter(Boolean).join(" · ");
  const stage = $("#viewer-stage");
  if (kind === "image") {
    stage.innerHTML = `<img class="viewer-image" id="viewer-image" src="${mediaUrl(path)}" alt="" />`;
    bindImageViewer();
  } else if (kind === "video") {
    stage.innerHTML = `<video id="viewer-video" src="${mediaUrl(path)}" controls></video>
      <div class="row"><button class="ghost" id="viewer-step" type="button">Frame step</button>
      <label><input id="viewer-loop" type="checkbox" /> Loop</label>
      <button class="ghost" id="viewer-full" type="button">Fullscreen</button></div>`;
    $("#viewer-step")?.addEventListener("click", () => {
      const video = $("#viewer-video");
      video.pause();
      video.currentTime = Math.min(video.duration || 0, video.currentTime + 1 / 30);
    });
    $("#viewer-loop")?.addEventListener("change", (e) => { $("#viewer-video").loop = e.target.checked; });
    $("#viewer-full")?.addEventListener("click", () => $("#viewer-video")?.requestFullscreen?.());
  } else if (kind === "audio") {
    stage.innerHTML = `<img class="thumb" src="${thumbUrl(path)}" alt="Waveform" />
      <audio id="viewer-audio" src="${mediaUrl(path)}" controls></audio>
      <label>Volume <input id="viewer-volume" type="range" min="0" max="1" step="0.05" value="1" /></label>
      <label><input id="viewer-loop" type="checkbox" /> Loop</label>`;
    $("#viewer-volume")?.addEventListener("input", (e) => { $("#viewer-audio").volume = Number(e.target.value); });
    $("#viewer-loop")?.addEventListener("change", (e) => { $("#viewer-audio").loop = e.target.checked; });
  } else {
    const data = await api(`/api/assets/text?path=${encodeURIComponent(path)}`);
    stage.innerHTML = `<pre class="viewer-text" id="viewer-text"></pre><button class="ghost" id="viewer-copy-text" type="button">Copy</button>`;
    $("#viewer-text").textContent = data.text || "";
    $("#viewer-copy-text")?.addEventListener("click", () => navigator.clipboard.writeText(data.text || ""));
  }
}

function bindImageViewer() {
  const img = $("#viewer-image");
  if (!img) return;
  const apply = () => {
    img.classList.toggle("actual", viewerState.zoom === "actual");
    img.style.transform = `translate(${viewerState.x}px, ${viewerState.y}px) scale(${viewerState.scale})`;
  };
  img.addEventListener("wheel", (e) => {
    e.preventDefault();
    viewerState.zoom = "actual";
    viewerState.scale = Math.max(0.2, Math.min(8, viewerState.scale + (e.deltaY < 0 ? 0.1 : -0.1)));
    apply();
  }, { passive: false });
  let drag = null;
  img.addEventListener("pointerdown", (e) => { drag = { x: e.clientX - viewerState.x, y: e.clientY - viewerState.y }; img.setPointerCapture(e.pointerId); });
  img.addEventListener("pointermove", (e) => {
    if (!drag) return;
    viewerState.x = e.clientX - drag.x;
    viewerState.y = e.clientY - drag.y;
    apply();
  });
  img.addEventListener("pointerup", () => { drag = null; });
  apply();
}

function currentViewerItem() {
  return viewerState.items[viewerState.index] || {};
}

async function reuseAsset(id) {
  const asset = (state.assets || []).find((item) => Number(item.id) === Number(id)) || currentViewerItem();
  const settings = typeof asset.settings === "string" ? JSON.parse(asset.settings || "{}") : (asset.settings || {});
  if (assetKind(asset) === "video") setScreen("video");
  else if (["audio", "music", "voice"].includes(asset.kind) || assetKind(asset) === "audio") setScreen("music");
  else setScreen("image");
  if ($("#img-prompt") && (asset.prompt || settings.prompt)) $("#img-prompt").value = asset.prompt || settings.prompt;
}

function bindViewerChrome() {
  $("#viewer-close")?.addEventListener("click", closeViewer);
  $("#viewer-prev")?.addEventListener("click", () => stepViewer(-1));
  $("#viewer-next")?.addEventListener("click", () => stepViewer(1));
  $("#viewer-fit")?.addEventListener("click", () => {
    viewerState.zoom = "fit";
    viewerState.scale = 1;
    viewerState.x = 0;
    viewerState.y = 0;
    const img = $("#viewer-image");
    if (img) {
      img.classList.remove("actual");
      img.style.transform = "";
    }
  });
  $("#viewer-100")?.addEventListener("click", () => {
    viewerState.zoom = "actual";
    viewerState.scale = 1;
    const img = $("#viewer-image");
    if (img) img.classList.add("actual");
  });
  $("#viewer-open")?.addEventListener("click", () => api("/api/assets/open", { method: "POST", body: JSON.stringify({ path: currentViewerItem().path, mode: "open" }) }));
  $("#viewer-folder")?.addEventListener("click", () => api("/api/assets/open", { method: "POST", body: JSON.stringify({ path: currentViewerItem().path, mode: "folder" }) }));
  $("#viewer-copy")?.addEventListener("click", () => navigator.clipboard.writeText(currentViewerItem().path || ""));
  $("#viewer-reuse")?.addEventListener("click", () => reuseAsset(currentViewerItem().id));
  $("#viewer-delete")?.addEventListener("click", async () => {
    const item = currentViewerItem();
    if (!item.id || !confirm("Delete this output?")) return;
    await api("/api/assets/delete", { method: "POST", body: JSON.stringify({ id: item.id }) });
    closeViewer();
    await refreshAll();
    render();
  });
}

async function boot() {
  bindChrome();
  bindViewerChrome();
  await refreshAll();
  render();
  connectEvents();
  await updateEstimates();
}

boot();
