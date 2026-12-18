import os
import sys
import json
import pytest
from unittest.mock import patch, MagicMock
import requests

# Ajouter le dossier parent au path pour pouvoir importer les modules du projet
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from nodify_client import NodifyClient
from workflow_engine import WorkflowEngine

# Importation de l'app Flask
# Note: Nous devons recharger ou mocker les constantes si elles sont fixes
import main
from main import app, nodify_assets, refresh_nodify_assets

# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------

@pytest.fixture
def client():
    """Crée un client de test pour l'application Flask."""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def mock_workflow():
    """Retourne un workflow JSON fictif valide."""
    return {
        "name": "test-bot",
        "assets": {"avatar_code": "AV-123"},
        "llm_config": {"provider": "ollama", "model_name": "test-model"},
        "ui_texts": {"welcome_message": "Hello Test", "bot_default_name": "TestBot"},
        "initial_state": {"persona": "You are a test bot."},
        "steps": [{"name": "respond", "context": "Hello", "script_after": "def run(s, o): return s"}]
    }

# -----------------------------------------------------------------------------
# Tests pour NodifyClient
# -----------------------------------------------------------------------------

class TestNodifyClient:
    
    @patch('nodify_client.requests.get')
    def test_fetch_content_success(self, mock_get):
        """Teste la récupération réussie de contenu."""
        mock_response = MagicMock()
        mock_response.text = '{"key": "value"}'
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        client = NodifyClient()
        result = client.fetch_content("CODE-123")
        
        assert result == '{"key": "value"}'

    @patch('nodify_client.requests.get')
    def test_fetch_content_failure(self, mock_get):
        """Teste la gestion d'erreur lors de la récupération."""
        # On utilise une exception Requests pour simuler une vraie erreur réseau
        mock_get.side_effect = requests.exceptions.ConnectionError("Connection Error")
        
        client = NodifyClient()
        result = client.fetch_content("CODE-ERROR")
        
        assert result is None

    @patch.dict(os.environ, {"CHATBOT_CONF_CODE": "WORKFLOW-TEST"})
    @patch.object(NodifyClient, 'fetch_content')
    def test_get_workflow_valid_json(self, mock_fetch):
        """Teste le parsing correct du workflow."""
        mock_fetch.return_value = json.dumps({"name": "Test"})
        
        client = NodifyClient()
        workflow = client.get_workflow()
        
        assert workflow is not None
        assert workflow["name"] == "Test"

    @patch.dict(os.environ, {"CHATBOT_CONF_CODE": ""})
    def test_get_workflow_empty_code(self):
        """Teste que rien n'est fetché si le code est vide."""
        client = NodifyClient()
        workflow = client.get_workflow()
        assert workflow is None

# -----------------------------------------------------------------------------
# Tests pour WorkflowEngine
# -----------------------------------------------------------------------------

class TestWorkflowEngine:
    
    def test_basic_execution(self):
        """Teste l'exécution simple d'un workflow avec un LLM mocké."""
        workflow = {
            "name": "Test",
            "initial_state": {},
            "steps": [{
                "name": "step1",
                "context": "Input: {{state.user_input}}",
                "script_after": "def run(state, output):\n    state['result'] = output.upper()\n    return state"
            }]
        }
        
        mock_llm = MagicMock()
        mock_llm.generate_stream.return_value = ["hello ", "world"]
        
        engine = WorkflowEngine(workflow, mock_llm)
        result = engine.run("test input")
        
        assert result['result'] == "HELLO WORLD"

# -----------------------------------------------------------------------------
# Tests pour les Endpoints Flask
# -----------------------------------------------------------------------------

class TestFlaskEndpoints:
    
    def test_meta_endpoint_empty(self, client):
        """Teste /meta quand aucun asset n'est chargé."""
        nodify_assets.clear()
        response = client.get('/meta')
        assert response.status_code == 200
        data = response.get_json()
        assert 'bot_name' in data

    def test_chat_ui_waiting_mode(self, client):
        """Teste que l'UI affiche l'écran d'attente si pas de workflow."""
        nodify_assets.clear()
        response = client.get('/')
        assert response.status_code == 200
        assert b"Configuration Pending" in response.data

    def test_webhook_invalid_key(self, client):
        """Teste le rejet du webhook avec une mauvaise clé API."""
        payload = {"appName": "Nodify-Chatbot", "contentConfigurationCode": "CODE-123"}
        response = client.post('/webhook', json=payload, headers={"X-Api-Key": "WRONG_KEY"})
        assert response.status_code == 403

    def test_webhook_invalid_app_name(self, client):
        """Teste le rejet du webhook avec un mauvais nom d'app."""
        payload = {"appName": "Wrong-App", "contentConfigurationCode": "CODE-123"}
        # On utilise la clé définie dans .env ou on la mock si nécessaire
        response = client.post('/webhook', json=payload, headers={"X-Api-Key": os.getenv("API_KEY", "test")})
        assert response.status_code == 400

    @patch('main.refresh_nodify_assets')
    def test_webhook_success(self, mock_refresh):
        """Teste le succès du webhook en forçant les variables globales."""
        # On force les variables globales du module main pour ce test
        original_app_name = main.APP_NAME
        original_api_key = main.API_KEY
        
        main.APP_NAME = "Nodify-Chatbot"
        main.API_KEY = "SECRET"

        with app.test_client() as client:
            payload = {
                "appName": "Nodify-Chatbot",
                "contentConfigurationCode": "NEW-CODE-123"
            }
            response = client.post('/webhook', 
                                   json=payload, 
                                   headers={"X-Api-Key": "SECRET"})
            
            assert response.status_code == 200
            assert os.environ.get("CHATBOT_CONF_CODE") == "NEW-CODE-123"
            mock_refresh.assert_called_once()

        # Restauration
        main.APP_NAME = original_app_name
        main.API_KEY = original_api_key

    @patch('main.nodify_assets', {"workflow": {"name": "Test"}, "avatar": "url.png"})
    def test_widget_config(self, client):
        """Teste l'endpoint de configuration du widget."""
        response = client.get('/widget-config')
        assert response.status_code == 200
        data = response.get_json()
        assert data['avatar_url'] == "url.png"

# -----------------------------------------------------------------------------
# Tests pour la logique de sécurité CORS
# -----------------------------------------------------------------------------

class TestCORS:
    def test_cors_headers_present(self, client):
        """Vérifie que les headers CORS sont ajoutés."""
        response = client.get('/meta')
        assert response.headers['Access-Control-Allow-Origin'] == '*'
        assert 'GET' in response.headers['Access-Control-Allow-Methods']