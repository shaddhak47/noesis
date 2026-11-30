# Third-party notices

Noesis uses the packages below to run the local voice room. Python package versions are from the release verification environment unless pinned in [requirements.txt](requirements.txt). The browser dependency graph and versions are recorded in [room/package-lock.json](room/package-lock.json).

## Runtime and build

| Component | Version | License |
| --- | --- | --- |
| Pipecat | 1.17.0 | [BSD-2-Clause](https://github.com/pipecat-ai/pipecat/blob/main/LICENSE) |
| Pipecat Playground prebuilt client | 1.5.0 | [BSD-2-Clause](https://github.com/pipecat-ai/pipecat-prebuilt) |
| Pipecat JavaScript client | 1.16.0 | [BSD-2-Clause](https://github.com/pipecat-ai/pipecat-client-web) |
| Pipecat SmallWebRTC transport | 1.11.2 | [BSD-2-Clause](https://github.com/pipecat-ai/pipecat-client-web-transports) |
| Moonshine Voice | 0.1.6 | [MIT](https://github.com/moonshine-ai/moonshine/blob/main/LICENSE) |
| Kokoro ONNX Python package | 0.6.1 | [MIT](https://github.com/thewh1teagle/kokoro-onnx/blob/main/LICENSE) |
| Ollama server, installed separately | Configurable | [MIT](https://github.com/ollama/ollama/blob/main/LICENSE) |
| python-dotenv | 1.1.1 | [BSD-3-Clause](https://github.com/theskumar/python-dotenv/blob/main/LICENSE) |
| aiohttp | 3.14.5 | [Apache-2.0 and MIT](https://github.com/aio-libs/aiohttp/blob/master/LICENSE.txt) |
| Pydantic | 2.14.4 | [MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE) |
| Loguru | 0.7.3 | [MIT](https://github.com/Delgan/loguru/blob/master/LICENSE) |
| aiortc | 1.17.0 | [BSD-3-Clause](https://github.com/aiortc/aiortc/blob/main/LICENSE) |
| ONNX Runtime | 1.32.0 | [MIT](https://github.com/microsoft/onnxruntime/blob/main/LICENSE) |
| FastAPI | 0.165.0 | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) |
| esbuild | 0.21.5 | [MIT](https://github.com/evanw/esbuild/blob/v0.21.5/LICENSE.md) |

The generated browser bundle includes its linked `app.js.LEGAL.txt` file. The prebuilt Playground and installed Python packages carry their upstream notices. Browser transitive dependencies include BSD-2-Clause Daily.js, Apache-2.0 RxJS, 0BSD tslib and packages marked MIT in the lockfile. The dependency packages and generated browser bundle are excluded from source control.

## Models and voices

| Asset | License |
| --- | --- |
| Moonshine English `tiny-streaming` STT | [MIT](https://github.com/moonshine-ai/moonshine/blob/main/docs/license.md) |
| Silero VAD bundled with Pipecat | [MIT](https://github.com/snakers4/silero-vad/blob/master/LICENSE) |
| Kokoro-82M v1.0 model and voice assets | [Apache-2.0](https://huggingface.co/hexgrad/Kokoro-82M) |
| Meta Llama 3.2 3B via Ollama | [Llama 3.2 Community License and Acceptable Use Policy](https://ollama.com/library/llama3.2) |

Ollama pulls the Llama weights separately. Pipecat and its speech services supply or fetch the other model assets. These notices describe the applicable upstream terms. No Noesis project license has been selected in the repository.
