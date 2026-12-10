# How to Build Long-Term Memory for AI Agents with mem0

## ChatGPT-Style Web Interface (Quick Start)

Launch the full web UI (streaming chat, conversation history, multi-user profiles, OSS/Cloud switcher, and Live Memory Inspector):

```bash
# 1. Activate the virtual environment (or create one & install requirements)
source .venv/bin/activate

# 2. (Optional) Start Qdrant in Docker — if skipped, the app automatically uses local embedded Qdrant in ./data/qdrant_db
docker compose -f docker/docker-compose.yml up -d

# 3. Run the web app (defaults to free local Ollama if no OpenAI key is set)
python run.py
```

Then open `http://127.0.0.1:8000`.
- **Free Local AI (No API keys):** Select **Ollama** in the top bar (make sure Ollama is running with `llama3.2` and `nomic-embed-text` pulled).
- **OpenAI / Mem0 Cloud:** Click **Settings & Keys** in the bottom-left sidebar to add `OPENAI_API_KEY` or `MEM0_API_KEY` (or edit `.env`).

## Deploy to Render

The repository includes a `render.yaml` Blueprint for the web app. It runs the FastAPI server with a persistent disk mounted at `/var/data`, where chat history and local Qdrant memory data are stored. The Blueprint uses a paid Render web-service plan because persistent disks are not available on free web services.

1. Push this project to your GitHub, GitLab, or Bitbucket repository.
2. In Render, choose **New** → **Blueprint**, connect the repository, and deploy the Blueprint.
3. When prompted, provide `OPENAI_API_KEY` as a secret. The deployed app uses OpenAI for chat and Mem0 OSS with embedded Qdrant for memory.
4. Open the deployed `onrender.com` URL after the deploy succeeds.

The local Ollama service on your computer is not reachable from Render. Use a hosted model provider for the deployed app. Keep API keys in Render environment variables; do not commit `.env`.

## CLI Tutorial Scripts Quick Start
1. Create a venv with Python 3.11+
2. Install requirements
3. Run code examples
4. Run `docker compose up -d` before running the example in the `oss` folder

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
