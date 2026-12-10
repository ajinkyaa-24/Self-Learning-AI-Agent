# Self-Learning AI Agent

A chat app that uses [Mem0](https://mem0.ai/) to save and recall useful facts across conversations. It includes streaming chat, conversation history, profile IDs, and a memory inspector.

## Run it locally

### Requirements

- Python 3.11 or newer
- [Ollama](https://ollama.com/) for local AI, or an OpenAI API key
- Docker is optional; without it, the app uses embedded Qdrant storage

### Install

```bash
git clone <your-repository-url>
cd <repository-folder>
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`.

### Start with Ollama (no API key)

Install and start Ollama, then download the chat and embedding models:

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

Start the app:

```bash
python run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). In the top bar, choose **Ollama**. If Ollama is running on another machine, set `OLLAMA_BASE_URL` to a URL the app server can reach.

### Start with OpenAI

Set `OPENAI_API_KEY` in your environment or in a local `.env` file, then run `python run.py`. Select **OpenAI** in the top bar. The key is used for chat and, with the OSS memory backend, memory extraction and embeddings.

Never commit `.env` or paste API keys into source files. `.gitignore` excludes `.env`, the virtual environment, and local data.

## Use the app

1. Choose a profile ID in the sidebar. A profile ID labels data; it is not a login or password.
2. Select an AI provider and model in the top bar.
3. Keep **Self-Learning Memory** enabled to recall relevant saved facts and learn from user messages. Turn it off for ordinary chat without memory.
4. Open **Memory Inspector** to search, add, or delete memories.
5. Use **Settings & Keys** to configure the provider and memory backend.

The **Mem0 OSS** backend stores data locally in `data/` by default: chat history is in SQLite and vector memories are in Qdrant. The optional **Mem0 Cloud** backend stores memories remotely and requires a `MEM0_API_KEY`; chat history remains in SQLite. Local data can be lost if the host uses temporary storage.

## Deploy to Render

The repository includes a `render.yaml` Blueprint. It configures a Python web service, mounts a persistent disk at `/var/data`, and sets the app to use that directory for chat and memory data. Persistent disks require a paid Render service plan. See [Render's disk documentation](https://render.com/docs/disks).

1. Push the repository, including `render.yaml`, to GitHub, GitLab, or Bitbucket.
2. In Render, choose **New → Blueprint** and connect the repository and branch.
3. Set `OPENAI_API_KEY` as a secret when Render prompts for it. The included Blueprint uses OpenAI chat and Mem0 OSS with embedded Qdrant.
4. Deploy, then open the service URL shown on the Render dashboard.

This repository currently supports **OpenAI** and **Ollama** as chat providers. A local Ollama installation on your computer cannot be reached by a hosted Render service through `localhost`; a hosted deployment needs a model provider reachable from Render. If using Ollama, configure an Ollama server reachable by the deployed app and set `OLLAMA_BASE_URL` accordingly.

## Public deployment and privacy

Anyone with a public service URL can open the app. Profile IDs do not authenticate users, so do not use this app to store sensitive information or treat profiles as private accounts. Add real authentication and per-user authorization before using it with private data or opening it to the public.

## Run the CLI examples

The repository also contains standalone Mem0 examples. Install the requirements above, configure the API keys or local services required by each example, then run the desired script. The examples in `oss/` use Qdrant; start it with `docker compose -f docker/docker-compose.yml up -d` first if you want Docker Qdrant instead of embedded storage.

## What is mem0?

Mem0 is a memory architecture that enables AI agents to maintain coherent, contextually rich conversations over extended periods. Unlike traditional approaches that struggle with fixed context windows, Mem0 intelligently extracts, consolidates, and retrieves only the most salient information from conversations.

Learn more at: https://mem0.ai/research

### Key Features

- **Two-Phase Memory Pipeline**: Extraction phase captures key facts from conversations, while the Update phase intelligently manages the knowledge base
- **Selective Memory Formation**: Stores only critical information rather than entire conversation chunks
- **Intelligent Operations**: Automatically determines whether to add, update, or delete memories
- **Efficient Retrieval**: Uses vector embeddings to quickly find relevant memories
- **Graph-Enhanced Option**: Mem0ᵍ variant represents memories as a directed labeled graph for complex relational reasoning

### Performance Benefits

- 26% higher accuracy compared to OpenAI's memory system
- 91% lower latency than full-context approaches
- 90% token savings, making it cost-effective at scale

Mem0 makes persistent, structured memory both powerful and practical, enabling AI assistants that truly remember user preferences, adapt to evolving contexts, and maintain coherent interactions across multiple sessions.

## Core Components

### Prompts

You can view the core prompts that power Mem0's memory system here: [prompts.py](https://github.com/mem0ai/mem0/blob/main/mem0/configs/prompts.py)

1. **MEMORY_ANSWER_PROMPT**: Guides the system to answer questions based on retrieved memories, ensuring responses are accurate, concise, and always helpful even when relevant memories aren't found.

2. **FACT_RETRIEVAL_PROMPT**: The extraction phase prompt that extracts structured facts from conversations. It identifies personal preferences, details, plans, activities, health information, and professional details from conversations, organizing them into a JSON list format.

3. **DEFAULT_UPDATE_MEMORY_PROMPT**: Handles the update phase, showing how the system manages memory through four operations:
   - ADD: Creates new memory entries with new IDs
   - UPDATE: Modifies existing memories while preserving IDs
   - DELETE: Removes contradicted memories
   - NONE: Makes no changes when information is already present

4. **PROCEDURAL_MEMORY_SYSTEM_PROMPT**: Creates comprehensive summaries of agent-human interactions with structured metadata.

The `get_update_memory_messages()` function combines retrieved memories with new facts, applying the update logic to maintain a coherent, non-redundant memory store.

### Configuration

Mem0 offers extensive configuration options to customize its behavior according to your needs. These configurations span across different components like vector stores, language models, embedders, and graph stores.

#### Complete Configuration Example

```python
# Complete config
config = {
    "vector_store": {
        "provider": "qdrant",
        "config": {"host": "localhost", "port": 6333},
    },
    "llm": {
        "provider": "openai",
        "config": {"api_key": "your-api-key", "model": "gpt-4"},
    },
    "embedder": {
        "provider": "openai",
        "config": {"api_key": "your-api-key", "model": "text-embedding-3-small"},
    },
    "graph_store": {
        "provider": "neo4j",
        "config": {
            "url": "neo4j+s://your-instance",
            "username": "neo4j",
            "password": "password",
        },
    },
    "history_db_path": "/path/to/history.db",
    "version": "v1.1",
    "custom_fact_extraction_prompt": "Optional custom prompt for fact extraction for memory",
    "custom_update_memory_prompt": "Optional custom prompt for update memory",
}
```

You can then configure the Memory via:

```python
config = {
    "vector_store": {
        "provider": "qdrant",
        "config": {
            "host": "localhost",
            "port": 6333,
        },
    },
}
m = Memory.from_config(config)
```

### Supported Components

#### LLMs
Mem0 includes built-in support for various popular large language models. Memory can utilize the LLM provided by the user, ensuring efficient use for specific needs.

[Learn more about LLM support](https://docs.mem0.ai/components/llms/overview)

#### Vector Databases
Mem0 includes built-in support for various popular databases. Memory can utilize the database provided by the user, ensuring efficient use for specific needs.

[Learn more about Vector Database support](https://docs.mem0.ai/components/vectordbs/overview)


## How It Works

### 1. Adding Memories

When you call `memory.add()`, here's what happens:

```python
# Basic usage
memory.add(messages, user_id="user123")
```

The process follows these steps:

1. **Message Parsing**
   - Messages are parsed into a format suitable for processing
   - System messages are filtered out
   - Source: `mem0/memory/main.py`

2. **Fact Extraction**
   - The system uses an LLM to extract key facts from the conversation
   - Facts are structured into a JSON format
   - Source: `mem0/memory/main.py`

3. **Memory Management**
   - New facts are compared with existing memories
   - The system decides whether to:
     - ADD new memories
     - UPDATE existing memories
     - DELETE contradicted memories
     - Do nothing (NONE)
   - Source: `mem0/memory/main.py`

4. **Storage**
   - Memories are stored in a vector database for semantic search
   - Optional graph storage for relational information
   - History tracking for all changes

### 2. Retrieving Memories

Memories can be retrieved in three ways:

```python
# Get by ID
memory.get(memory_id)

# Search semantically
memory.search(query="What do you know about me?", user_id="user123")

# Get all memories
memory.get_all(user_id="user123")
```

## Key Takeaways

1. **Intelligent Storage**: Don't just store raw conversations - extract and store meaningful facts
2. **Semantic Search**: Use embeddings to enable natural language search
3. **Memory Management**: Implement a system to handle updates and contradictions
4. **History Tracking**: Keep track of changes for debugging and auditing
