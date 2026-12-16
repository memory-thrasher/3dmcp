# Text-to-3D-Model: Research Notes (2026-12-15)

Task context: we want an agent (me, or a dispatched model) to turn a text prompt into a
printable 3D model (OBJ/STL). Test case: two-piece screw-together plastic grommet,
OD 10mm / ID 6.3mm, 1.5mm thick, support-minimizing orientation.

## 1. The problem splits into two different classes

### Class A — artistic / organic text-to-3D (mesh generators)
Dedicated diffusion/flow models that emit meshes (usually textured GLB/OBJ):
- **Hunyuan3D 2.x** (Tencent) — open source, text+image, DiT shape + Paint texture; exports OBJ/STL/GLB/3MF. Claims SOTA on ULIP-T/I text-alignment metrics (0.65–0.72 vs TRELLIS 0.55–0.61).
- **TRELLIS 2** (Microsoft, Dec 2025) — 4B param, O-Voxel sparse structure, sharp features, PBR materials, ~3s on H100. Image-first.
- **Tripo3D / Meshy** — commercial SaaS + APIs; fast iteration, "print-ready STL" marketing.
- **Step1X-3D** (open, watertight TSDF + marching cubes), **Hi3DGen** (ByteDance, geometry-first, no texture, "crispy edges"), **TripoSR**, **LGM**, **Shap-E** (older), **SAM 3D** (Meta), **WorldGen/Marble/Seed3D** (scenes/worlds).

**Verdict for functional parts:** these optimize *visual plausibility*, not dimensional
fidelity. No dimension control, no parametric editability, threads/fasteners essentially
out of reach, watertightness not guaranteed at the tolerance a screw joint needs.
Wrong tool for a grommet; right tool for statues, props, terrain, game assets.

### Class B — text-to-CAD (the relevant class for the grommet)
**Dominant pattern: code-as-intermediary.** LLM emits *parametric CAD code*
(OpenSCAD / CadQuery / build123d / KCL), a deterministic kernel evaluates it into solid
geometry, export to STL/STEP. Rationale (Artificialus, CADAM docs): "LLMs hallucinate;
parametric CAD engines do not."

Open-source / practical:
- **CADAM** (YC W25, GPL-3, ~4.3k stars): Claude/Gemini/OpenAI → OpenSCAD code → WASM
  kernel in-browser; auto-extracted parameters become sliders; bundles BOSL/BOSL2/MCAD
  (pre-built threads, connectors). Exports STL/SCAD/DXF. Founder: "AI TinkerCAD",
  "iteration-ready, not manufacturing-ready".
- **CQAsk**: LLM → CadQuery → STL/STEP, open source CLI/web.
- **MakeMe**: text → OpenSCAD, runs on CPU.
- **Zoo (ex-KittyCAD)**: ML-ephant Text-to-CAD API + Design Studio (KCL language,
  B-Rep/STEP output, proprietary geometry engine). ~$10M raised. Press testing:
  "mixed results... requires users to avoid vague and nebulous concepts."
- **CQAsk / CadQuery-mcp / FreeCAD MCP**: agent+kernel integrations.
- Vendor copilots: SolidWorks AI/AURA, Fusion AI, NX AI, Creo AI, Ansys/SimScale agents.

Kernels available locally or installable: **Blender (installed)**, OpenSCAD (apt),
CadQuery/build123d on OCCT (pip), trimesh (pip, mesh ops/validation), FreeCAD (apt).

Academic lineage (command-sequence / B-rep generation):
- DeepCAD (ICCV 2021) → HNC (ICML 2023) → BrepGen (2024) → **Text2CAD** (NeurIPS 2024
  Spotlight, beginner→expert prompts) → CAD-Llama (CVPR 2025, SPCC sequences) →
  **Cadrille** (ICLR 2026 Oral, multimodal + online RL), **Seek-CAD** (ICLR 2026,
  self-refining w/ local DeepSeek-R1 + RAG + visual feedback), **ToolCAD** (tool-using
  agents + curriculum RL), HistCAD (2026 dataset), **Graph-CAD** (ICLR 2026).

## 2. How well does it actually work? (evidence)

- **Graph-CAD** (ICLR 2026): general models writing raw bpy code fail badly —
  **48.4% syntax error rate for Qwen-Plus**; graph-mediated + fine-tuned Qwen3-8B on
  BlendGeo (12k samples) → **2.0% syntax error rate**. Mediated representations +
  domain fine-tuning are worth ~24x on executability.
- **CADAM HN thread (practitioners):** "AI is surprisingly good with openscad" but
  hallucinates library functions and fails to close geometry (missing epsilon on
  unions); "mixed results with Chat n OpenSCAD"; open-weights models "up to but not
  beyond" closed frontier models — Claude/Gemini most reliable for codegen. Precise
  dimensioned prompts work well; vague prompts fail. ~15 min vs hours of manual CAD.
- **Zoo Text-to-CAD:** mixed results per trade press; gear assemblies printed and fit
  in one user report; vague concepts fail.
- **neuralCAD-Edit benchmark:** even frontier models (GPT-5.2 class) lag human experts
  at CAD *editing*; failure mode is "compositional visual reasoning" (topology/depth);
  VLM self-judges are biased over-optimistic vs human experts.
- **Benchmarks are weak:** Artificialus: "The metrics don't exist" for physical design
  output; CADAM's published "benchmarks" are qualitative showcases. Geometric metrics
  used in research (Chamfer, Hausdorff, MMD, JSD) measure shape similarity, not
  manufacturability or dimensional compliance.

## 3. Synthesis — what actually works today

1. **Raw mesh synthesis by an LLM (our baseline test) is the wrong floor to build on** —
   it fails on arithmetic at scale (helical threads, consistent winding), cannot
   self-validate, and produces non-editable output.
2. **The working pattern is: LLM writes parametric CAD code → deterministic kernel →
   mesh export → programmatic validation loop** (watertight? manifold? bounding box
   matches spec? volume sane?) **→ render + visual check → iterate.**
   - Kernel choice: CadQuery/build123d (OCCT, STEP out, threads via libraries),
     OpenSCAD (easy, BOSL2 threads, no STEP), Blender (installed; mesh-level ops).
   - Thread libraries exist (BOSL2 `threads()`, CadQuery community) — never hand-roll.
3. **Validation is the missing layer.** Everything that works pairs generation with
   executable checks; the research trend (Seek-CAD, ToolCAD, Cadrille) is adding
   visual/self-critique feedback loops.
4. For artistic objects, dedicated text-to-3D models (Hunyuan3D, TRELLIS) are fine and
   fast — different tool, different success criteria.

## 4. Baseline floor test (in flight)

- Agent: Qwen4-35B-A3B via pool-text-md (worker agent), one-shot, hand-composed OBJ.
- Constraints: no CAD kernel, no geometry libs, no scripts, write tool only.
- Deliverables: baseline/grommet_qwen_direct.obj + NOTES_qwen_direct.md.
- Grading: tools/validate_mesh.py (trimesh): bbox vs 10/6.3mm spec, watertightness,
  winding consistency, per-part stats, thread feasibility.

## Sources (retrieved 2026-12-15)
- https://converter.brightcoding.dev/blog/graph-cad-why-top-ai-researchers-abandoned-end-to-end-cad-generation
- https://artificialus.com/articles/ai-generated-physical-design-chatgpt-moment
- https://www.wispaper.ai/en/blog/neuralcad-edit-multimodal-instructed-3d-cad-model-editing-20260420/eng
- https://news.ycombinator.com/item?id=45140921 (CADAM Show HN thread)
- https://themenonlab.blog/blog/cadam-text-to-cad-browser-claude-webassembly/
- https://3dprintingindustry.com/news/open-source-ai-text-to-cad-software-by-zoo-unlocks-accessible-3d-design-236964/
- https://github.com/010zx00x1/Awesome-Physical-Engineering-AI (tool/model landscape)
- https://blog.icod.de/2026/05/02/ai-3d-models-godot-unity-local/ (model/format matrix)
- https://apatero.com/blog/trellis-2-comfyui-image-to-3d-complete-guide-2025 (TRELLIS 2)
- https://stepfun-ai.github.io/Step1X-3D/