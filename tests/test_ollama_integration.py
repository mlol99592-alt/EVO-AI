"""Genuine local Ollama integration tests. Never pull/download models."""
import os
import pytest
from backend.ollama import BackendError,OllamaBackend,is_embedding_model

@pytest.fixture(scope='module')
def local_ollama():
    api=OllamaBackend(timeout=300)
    try:details=api.list_model_details()
    except BackendError:pytest.skip('No local Ollama service; genuine integration test not run.')
    if not details:pytest.skip('Local Ollama is running but no model is installed; no model is pulled by tests.')
    return api,details

@pytest.mark.integration
def test_real_local_chat_stream(local_ollama):
    api,details=local_ollama
    chat_models=[m for m in details if not is_embedding_model(m['name'])]
    requested=os.environ.get('EVO_AI_TEST_CHAT_MODEL')
    model=next((m['name'] for m in chat_models if requested==m['name']),None) if requested else None
    if not model and chat_models:model=min(chat_models,key=lambda item:item.get('size',float('inf')))['name']
    if not model:pytest.skip('No chat-capable model installed in local Ollama.')
    text=''.join(api.chat_stream(model,[{'role':'user','content':'Reply with one short greeting.'}],temperature=0.0,options={'num_predict':48,'num_ctx':2048}))
    assert text.strip(),f'Ollama returned an empty chat response for installed model {model}'

@pytest.mark.integration
def test_real_local_embeddings(local_ollama):
    api,details=local_ollama
    model=next((m['name'] for m in details if is_embedding_model(m['name'])),None)
    if not model:pytest.skip('No recognized local embedding model installed; no embedding model is pulled by tests.')
    vectors=api.embed(model,['Arabic: مرحبا','English: hello'])
    assert len(vectors)==2 and len(vectors[0])>1 and len(vectors[0])==len(vectors[1])
