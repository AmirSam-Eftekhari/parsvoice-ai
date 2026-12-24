# ParsVoice AI — Project Status

Last updated: 2026-12-24

## Current direction

ParsVoice is a local-first Persian text-to-speech project. The intended workflow is to run the application on the user's own computer. GitHub is used for source code, documentation, and releases; the project is not intended to be a hosted cloud TTS service.

## Current implementation

- Local Gradio interface.
- Persian text normalization and long-form chunking.
- Model-swappable engine architecture.
- Local V6 runtime integration with a separately configured Python environment.
- Reference-audio input and WAV output.
- Input validation and UI security safeguards.
- Local runtime configuration through `config.local.json`.

The repository does not include model weights. A working UI launch does not, by itself, confirm that a model is installed or that audio generation will succeed.

## Important limitations

- Output quality, pronunciation, and long-form consistency still require further evaluation.
- Persian decimal numbers and some number-reading cases need additional testing.
- Reference-audio quality can affect voice similarity and output quality. Long or irregular pauses and background noise may also affect results.
- The V6 generation workflow requires reference audio.
- Consent metadata is not currently enforced by the V6 generation path. Use only your own voice or audio for which you have explicit permission.
- Local model paths and runtime dependencies must be configured on each machine.

## Model and licensing status

- Audio8 is experimental. Its data provenance and licensing review is unresolved; it is not cleared for commercial use.
- Third-party model code, weights, datasets, and dependencies retain their own licenses and terms.
- The project's license, if present, applies only to the project materials it explicitly covers. It does not grant rights to third-party assets.

## Before a public release

- Complete the remaining model and dataset license review.
- Verify installation and generation on a clean environment.
- Run the documented test suite and record the actual results.
- Review all documentation and example configuration files for private paths, credentials, and personal reference-audio data.
- Confirm that every distributed model and dependency is used in accordance with its license.

## Status summary

The repository is under active development. It is suitable for local engineering and evaluation, but it should not be presented as a fully validated, production-ready, or commercially cleared Persian TTS product.
