 <div align="center">

# ParsVoice AI

### Persian Text-to-Speech · Local-First · Experimental

A research-oriented project exploring natural Persian speech generation, text normalization, reference-based voice synthesis, and long-form audio generation.

**Project Status: Work in Progress — Not Production Ready**

[Project Status](PROJECT_STATUS.md) · [Persian User Guide](docs/USER_GUIDE_FA.md) · [License](LICENSE) · [License Audit](docs/LICENSE_AUDIT.md)

</div>

---

## 1. Important Notice

**ParsVoice AI is unfinished and experimental.**

The project is under active development. The local V6 runtime has been integrated and exercised, but the system has not yet achieved consistently reliable, production-grade speech quality.

Possible issues include:

- Incorrect pronunciation of Persian words, numbers, dates, and names.
- Unnatural phrasing or intonation.
- Variations in reference-speaker similarity.
- Missing or repeated words in longer passages.
- Variable generation latency and hardware compatibility.

This repository is intended for research, learning, and noncommercial experimentation. It is not a production-ready speech service.

Automated tests validate software behavior and integration paths. They do not prove that generated speech is consistently accurate or natural.

## 2. Project Overview

ParsVoice AI is a local-first Persian text-to-speech project.

Its primary objective is to provide a modular environment for experimenting with Persian text processing, reference-based speech generation, and audio evaluation on a user's own computer.

The project focuses on:

- Persian text normalization.
- Numbers, dates, times, punctuation, and mixed Persian/Latin text.
- Sentence-aware chunking for longer passages.
- Reference-based voice generation.
- Modular and replaceable TTS engines.
- A local Persian right-to-left interface.
- WAV generation and basic runtime metrics.
- Automated software tests and evaluation utilities.

The project does not currently claim production-level speech quality.

## 3. Architecture

The repository is organized into separate modules:

```text
ParsVoice AI
|
|-- app.py
|-- pyproject.toml
|-- config.local.example.json
|
|-- src/
|   |-- parsvoice/
|       |-- normalize/
|       |-- chunking/
|       |-- engines/
|       |-- consent/
|       |-- safety/
|       |-- eval/
|       |-- ui/
|
|-- scripts/
|-- tests/
|-- benchmarks/
|
|-- docs/
|   |-- APP_RUNBOOK.md
|   |-- LICENSE_AUDIT.md
|   |-- PHASE2_REPORT.md
|   |-- USER_GUIDE_FA.md
|
|-- PROJECT_STATUS.md
|-- LICENSE
|-- README.md
```

The application interface and the V6 speech runtime use separate Python environments.

Model weights are not included in this repository.

## 4. Requirements

The documented setup targets Windows.

Requirements:

- Windows 10 or Windows 11.
- Python 3.10 or newer.
- Python 3.12 recommended for the documented setup.
- Git.
- A compatible local speech runtime.
- The required model checkpoint and reference audio.
- Sufficient RAM, storage, and compatible hardware for the selected model.

The application interface uses Gradio. Gradio 6 is recommended.

## 5. Installation

### Step 1 — Clone the repository

Open PowerShell and run:

```powershell
git clone https://github.com/AmirSam-Eftekhari/parsvoice-ai.git
```

Enter the repository directory:

```powershell
cd parsvoice-ai
```

### Step 2 — Create a separate Python environment

```powershell
py -3.12 -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the environment's Python executable directly.

### Step 3 — Install the application

Upgrade pip:

```powershell
python -m pip install --upgrade pip
```

Install ParsVoice and its application dependencies:

```powershell
python -m pip install -e ".[app]"
```

Keep this environment separate from the Python environment used by the speech engine.

### Step 4 — Configure the local runtime

Create a local configuration file:

```powershell
Copy-Item config.local.example.json config.local.json
```

Open it:

```powershell
notepad config.local.json
```

Configure the paths for:

- The Python executable used by the V6 runtime.
- The V6 engine directory.
- The model checkpoint.
- The reference audio recording.

Use paths that actually exist on your own computer.

Alternatively, the runtime supports the relevant `PARSVOICE_V6_*` environment variables.

Do not publish your local configuration file.

### Step 5 — Start the application

Run:

```powershell
python app.py
```

Open the following address in your browser:

```text
http://127.0.0.1:7860
```

The application is designed for local use. Public sharing and public network exposure are not part of the documented workflow.

## 6. Basic Usage

After launching the application:

1. Select or upload a reference audio recording.
2. Enter the Persian text you want to synthesize.
3. Review the available generation settings.
4. Start speech generation.
5. Wait for the generation process to finish.
6. Listen to the generated audio.
7. Inspect the resulting WAV file.
8. Evaluate pronunciation, naturalness, omissions, repetitions, and speaker similarity.

A successful application launch does not necessarily mean that the speech model has loaded correctly.

The quality of the output depends on the selected engine, model, reference recording, input text, and runtime environment.

For detailed Persian instructions, see:

[Persian User Guide](docs/USER_GUIDE_FA.md)

## 7. Reference Audio and Consent

Only use your own voice or a recording for which you have explicit permission to create synthetic speech.

Reference audio quality can significantly affect the result.

The following recording conditions may reduce output quality:

- Background noise.
- Long or irregular pauses.
- Clipping or distortion.
- Inconsistent recording volume.
- Poor recording quality.

**Current limitation:** consent-related utilities exist in the repository, but the current V6 generation interface does not independently verify a consent record before generation.

Users remain responsible for obtaining permission and respecting the rights of the person whose voice is used.

Do not use the project to impersonate people or mislead listeners.

## 8. Model and Dependency Licensing

The ParsVoice project license applies to the original project material covered by that license.

It does not automatically grant rights to:

- Third-party source code.
- Pretrained model weights.
- Training datasets.
- Reference recordings.
- External audio assets.
- Python dependencies.

Each external component is subject to its own license and usage conditions.

Some experimental model components have unresolved licensing or data-provenance questions. Their inclusion in the repository does not mean they are approved for commercial use.

Review the license and provenance of every model before distributing or using it.

See:

[License Audit](docs/LICENSE_AUDIT.md)

## 9. License

The original project material is distributed under the **PolyForm Noncommercial License 1.0.0**.

Commercial use of material covered by this license is not permitted under its terms.

Read the complete license:

[LICENSE](LICENSE)

Third-party components remain subject to their own licenses. The ParsVoice license does not override third-party licensing conditions.

This license designation should not be interpreted as granting commercial rights to any external model, dataset, or dependency.

## 10. Development Status

ParsVoice AI is an unfinished research and development project.

Current development priorities include:

- Improving natural Persian pronunciation.
- Improving the pronunciation of numbers, dates, times, and names.
- Reducing omissions and repetitions in long-form generation.
- Improving reference-speaker consistency.
- Evaluating latency and hardware resource usage.
- Improving the user interface and installation experience.
- Completing third-party model and dataset license reviews.
- Strengthening consent enforcement in the generation workflow.
- Expanding end-to-end speech quality evaluation.

The project should be considered experimental until these areas have been sufficiently validated.

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for additional information.

---

<div align="center">

**ParsVoice AI**

An unfinished, local-first research project for Persian speech generation.

</div>