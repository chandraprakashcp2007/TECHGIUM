# AI models: what is used and why

Battery-health decisions come only from the small models in the first table. Speech and language
models never decide or change a health result.

## Battery models

| Model | Task | Status |
|---|---|---|
| Linear regression on charge in three voltage bands | SOH | In use. 3.98 points mean error, 24 cells |
| Split conformal over cells | 90% interval | In use |
| Ridge regression on SOH, slope and age | RUL | Runs, but every result is withheld |
| Hybrid, gradient boosting, random forest | SOH | Tested, not used. See [results](results/step3.md) |
| Logistic regression risk score | Abstention | Tested, not used |

No large network was trained. Ten training cells per fold do not justify one.

## Speech models (optional, 495 MB, run on this computer)

| Purpose | Model | Size | Licence |
|---|---|---|---|
| Tamil speech | [facebook/mms-tts-tam](https://huggingface.co/facebook/mms-tts-tam), ONNX | 109 MB | CC BY-NC 4.0, **non-commercial only** |
| English speech | [facebook/mms-tts-eng](https://huggingface.co/facebook/mms-tts-eng), ONNX | 109 MB | CC BY-NC 4.0, **non-commercial only** |
| Tamil voice input | AI4Bharat IndicConformer, int8 | 178 MB | MIT |
| English voice input | Whisper tiny, int8 | 99 MB | MIT |

Install with `uv sync --extra voice`, then `uv run python -m healthhalo voice-models`. Each file is
checked against a fixed SHA-256. Measured on the development laptop, processor only: about 0.6 s for a
new Tamil sentence, under 0.1 s to recognise a short one after the first use. The server uses about
690 MB of memory with both Tamil models loaded.

The Docker image leaves all speech models out. When they are missing, the page uses a voice that is
installed on the visitor's own device, if there is one for the language.

A commercial product must replace the two speech voices.

## HALO AI

HALO AI has no generative model by default. It matches a question to one of 18 topics by shared
letter groups, calls a backend tool and fills a prepared sentence in English, Tamil or Tanglish.
General questions get a passage from these documents, with its source.

| Option considered | Decision |
|---|---|
| Local language model through Ollama or another OpenAI-compatible server | Supported, off. Nothing is installed, and the laptop had about 2.8 GB of free memory |
| Hosted Hugging Face models | Supported only with `HEALTHHALO_LLM_EXTERNAL=1`. It would send the question and battery facts outside |
| Neural text embeddings for topic matching | Not added. Matching is 88% on the test questions; try this if real users do worse |

If a language model is connected, it may only reword a finished answer. It never sees a phone number.
It must write `{fact:soh.value}` instead of a number; any draft with a digit, a number word or an
unknown fact is thrown away and the prepared sentence is used. This path is tested with a fake
server. **No real language model has been tested.** Details are in [assistant.md](assistant.md).

## Not used

No Hugging Face token exists. No battery data, voice recording or phone number is sent to any model
provider.
