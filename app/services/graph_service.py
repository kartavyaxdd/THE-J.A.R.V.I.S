import logging
import json
import os
import re
import ast
import hashlib
from pathlib import Path
from typing import Dict, List, Any, Optional
import networkx as nx

logger = logging.getLogger("J.A.R.V.I.S")

# Instructions for Groq to extract triples — strict personal-fact-only filter
TRIPLE_EXTRACTION_PROMPT = """
You are a Knowledge Graph extraction engine for a personal AI assistant.
Your ONLY job is to extract PERMANENT PERSONAL FACTS about the user or people/things they mention.

STRICT RULES — what to extract:
- Personal identity: name, age, nationality, occupation, location, relationships
- Persistent preferences: favourite food, music taste, hobbies, dislikes, habits
- People in the user's life: friends, family, colleagues — and facts about them
- Ongoing situations: where they live/work, what they own, what they study

NEVER extract from:
- Commands or task requests ("remind me", "open", "search", "find", "play", "set", "create", "show", "help", "calculate")
- Questions ("what is", "how do", "who is", "can you", "tell me")
- One-time events or temporary states ("remind me at 5pm", "search for jobs")
- Greetings, thanks, small talk, or test messages
- Things Jarvis said or did
- Technical topics (code, files, APIs) unless the USER personally works on them

Format: JSON array of [Subject, Relationship, Object] triples.
- Use "USER" for the human speaker.
- Use Title Case for person names.
- Keep triples atomic and specific.

Example: "My name is Kshitij and I work as a developer in Mumbai"
[
  ["USER", "has name", "Kshitij"],
  ["USER", "works as", "developer"],
  ["USER", "lives in", "Mumbai"]
]

Example: "remind me to drink water every 30 minutes"
[]

Example: "open YouTube for me"
[]

Example: "what is the weather today"
[]

Example: "My friend Alex loves coffee and works at Google"
[
  ["Alex", "is friend of", "USER"],
  ["Alex", "loves", "coffee"],
  ["Alex", "works at", "Google"]
]

If the message contains NO permanent personal facts, return exactly: []

User Message:
{message}
"""

# Verbs that signal the user is giving a command — skip immediately without calling LLM
_COMMAND_PREFIXES = (
    "remind ", "set ", "open ", "close ", "search ", "find ", "look up",
    "play ", "pause ", "stop ", "start ", "create ", "make ", "add ",
    "delete ", "remove ", "show ", "hide ", "tell me", "what is", "what are",
    "what was", "what will", "who is", "who are", "how do", "how can",
    "how to", "when is", "where is", "why is", "can you", "could you",
    "please ", "calculate ", "compute ", "run ", "execute ", "write ",
    "save ", "download ", "upload ", "send ", "check ", "list ",
    "turn on", "turn off", "mute", "unmute", "restart", "shutdown",
    "help me", "help ", "get me", "give me", "fetch ",
)

class GraphService:
    """
    Maintains a Knowledge Graph of entities and relationships using NetworkX.
    Persists to a lightweight JSON file.
    Can render an interactive 3D HTML visualization using pyvis.
    """
    def __init__(self, soul_data_dir: Path, groq_service: Any):
        self.soul_dir = Path(soul_data_dir)
        self.graph_file = self.soul_dir / "knowledge_graph.json"
        self.groq_service = groq_service
        
        # Directed graph to represent Subject -> Relationship -> Object
        self.graph = nx.DiGraph()
        self._load_graph()
        # Clean out codebase-indexing junk and stale non-personal nodes on every startup
        self.prune_junk()

    def _load_graph(self):
        """Load the graph from JSON if it exists."""
        if self.graph_file.exists():
            try:
                with open(self.graph_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.graph = nx.node_link_graph(data, edges="edges")
                logger.info("Loaded knowledge graph with %d nodes and %d edges", 
                            self.graph.number_of_nodes(), self.graph.number_of_edges())
            except Exception as e:
                logger.error("Failed to load knowledge graph: %s", e)
                self.graph = nx.DiGraph()
        else:
            # Initialize with core entities
            self.graph.add_node("USER", type="Person")
            self.graph.add_node("JARVIS", type="AI")
            self._save_graph()

    def _save_graph(self):
        """Save the graph to JSON."""
        try:
            data = nx.node_link_data(self.graph, edges="edges")
            with open(self.graph_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error("Failed to save knowledge graph: %s", e)

    def extract_and_add_triples(self, user_message: str):
        """
        Extract triples from a user message using the LLM and add them to the graph.
        Only stores permanent personal facts — never commands, questions, or tasks.
        """
        msg = user_message.strip()

        # Skip too-short messages
        if len(msg.split()) < 4:
            return

        # Skip questions (ends with ?)
        if msg.rstrip().endswith("?"):
            return

        # Skip messages that start with a command verb (fast path — no LLM call)
        msg_lower = msg.lower()
        if any(msg_lower.startswith(prefix) for prefix in _COMMAND_PREFIXES):
            logger.debug("Graph: skipping command message: %s", msg[:60])
            return

        # Skip if message contains no first-person subject or name reference
        # (pure task messages often have none)
        personal_signals = ("my ", "i ", "i'm ", "i am ", "i've ", "i have ",
                            "i was ", "i work", "i live", "i like", "i love",
                            "i hate", "i prefer", "i'm ", "mine ", "our ",
                            "we ", "her ", "his ", "their ")
        # Allow through if it mentions a person name (Title Case word) even without "I"
        has_title_case_name = bool(re.search(r'\b[A-Z][a-z]{2,}\b', msg))
        has_personal_signal = any(s in msg_lower for s in personal_signals)
        if not has_personal_signal and not has_title_case_name:
            logger.debug("Graph: no personal signal, skipping: %s", msg[:60])
            return

        prompt = TRIPLE_EXTRACTION_PROMPT.replace("{message}", msg)
        
        try:
            # Use background_completion to avoid blocking the asyncio event loop
            # from a background thread (LangChain invoke() is not safe from daemon threads)
            response_text = self.groq_service.background_completion(
                system=prompt,
                user=msg,
                model_task="fast",
            )
            
            # Clean response to find JSON array
            json_match = re.search(r'\[.*\]', response_text.replace('\n', ' '))
            if not json_match:
                return
                
            triples = json.loads(json_match.group(0))
            if not isinstance(triples, list):
                return
                
            added_count = 0
            for triple in triples:
                if isinstance(triple, list) and len(triple) == 3:
                    sub, rel, obj = [str(x).strip() for x in triple]
                    if sub and rel and obj:
                        logger.debug("Extracting triple: %s -> %s -> %s", sub, rel, obj)
                        self.add_triple(sub, rel, obj)
                        added_count += 1
                        
            if added_count > 0:
                logger.info("Added %d new facts to Knowledge Graph from message: %s", added_count, user_message[:100])
                self._save_graph()
            else:
                logger.debug("No triples extracted from message: %s", user_message[:100])
                
        except json.JSONDecodeError:
            pass # LLM didn't return perfect JSON
        except Exception as e:
            logger.warning("Error extracting graph triples: %s", e)

    def _normalize_entity_name(self, name: str) -> str:
        """
        Normalize entity names to prevent duplicates.
        For person names, capitalize first letter of each word.
        For other entities, preserve original but use consistent casing.
        """
        if not name or name in ["USER", "JARVIS"]:
            return name
        
        # If it looks like a person name (starts with capital, or all lowercase short word)
        # Normalize to Title Case
        name_lower = name.lower().strip()
        if len(name) < 30 and (name[0].isupper() or name.islower()):
            # Check if it's likely a person name (not a concept like "lifting heavy")
            if not any(word in name_lower for word in ["lifts", "heavy", "likes", "hates", "works", "lives"]):
                return name.title()
        
        return name.strip()

    def add_triple(self, subject: str, relationship: str, obj: str, subject_type: str = "Entity", object_type: str = "Entity"):
        """Add a single relationship to the graph."""
        # Normalize entity names to prevent duplicates
        subject = self._normalize_entity_name(subject)
        obj = self._normalize_entity_name(obj)
        
        # Check for existing node with different casing
        existing_subject = None
        existing_obj = None
        for node in self.graph.nodes():
            if str(node).lower() == subject.lower():
                existing_subject = node
                subject = node  # Use existing node
                break
        
        for node in self.graph.nodes():
            if str(node).lower() == obj.lower():
                existing_obj = node
                obj = node  # Use existing node
                break
        
        # Add nodes if they don't exist
        if not self.graph.has_node(subject):
            self.graph.add_node(subject, type=subject_type)
        else:
            # Update type if provided and not already set as a specific code type
            if subject_type != "Entity":
                self.graph.nodes[subject]["type"] = subject_type

        if not self.graph.has_node(obj):
            self.graph.add_node(obj, type=object_type)
        else:
            if object_type != "Entity":
                self.graph.nodes[obj]["type"] = object_type
            
        # Add the edge with the relationship as an attribute (only if it doesn't exist)
        if not self.graph.has_edge(subject, obj) or self.graph.edges[subject, obj].get("relation") != relationship:
            self.graph.add_edge(subject, obj, relation=relationship)

    def prune_junk(self) -> int:
        """
        Remove all non-personal nodes from the graph.
        Keeps only: USER, JARVIS, Person, and generic Entity nodes that
        are directly connected to USER or a named person.
        Removes: File, Class, Function, Method, Module, Project nodes
        and any orphan Entity nodes not connected to USER.
        Returns the number of nodes removed.
        """
        _CODE_TYPES = {"File", "Class", "Function", "Method", "Module", "Project", "AI"}
        to_remove = []

        for node, data in list(self.graph.nodes(data=True)):
            node_type = data.get("type", "Entity")

            # Always keep USER
            if node == "USER":
                continue

            # Remove all codebase indexing nodes
            if node_type in _CODE_TYPES:
                to_remove.append(node)
                continue

            # Remove JARVIS (not a useful graph node)
            if node == "JARVIS":
                to_remove.append(node)
                continue

            # Remove Entity nodes that aren't connected to USER at all
            if node_type == "Entity":
                connected_to_user = (
                    self.graph.has_edge("USER", node) or
                    self.graph.has_edge(node, "USER")
                )
                if not connected_to_user:
                    to_remove.append(node)
                    continue

        self.graph.remove_nodes_from(to_remove)
        if to_remove:
            self._save_graph()
            logger.info("Graph pruned: removed %d junk nodes. Remaining: %d nodes, %d edges",
                        len(to_remove), self.graph.number_of_nodes(), self.graph.number_of_edges())
        return len(to_remove)

    def index_codebase(self, root_dir: Optional[Path] = None):
        """
        Scan the project directory and index files, classes, and functions into the graph.
        """
        root_dir = root_dir or Path(os.getcwd())
        logger.info(f"Project Architect: Indexing codebase at {root_dir}")
        
        ignored_dirs = {".venv", "__pycache__", ".git", ".gemini", "database", "lib", "node_modules"}
        
        for root, dirs, files in os.walk(root_dir):
            # Skip ignored directories
            dirs[:] = [d for d in dirs if d not in ignored_dirs]
            
            for file in files:
                if file.endswith(".py"):
                    file_path = Path(root) / file
                    rel_path = file_path.relative_to(root_dir)
                    file_node = f"File: {rel_path}"
                    
                    # Add file node
                    self.add_triple(file_node, "exists in", "PROJECT", subject_type="File", object_type="Project")
                    
                    try:
                        self._parse_python_file(file_path, file_node)
                    except Exception as e:
                        logger.warning(f"Failed to parse {file_path}: {e}")

        # Save once at the end instead of on every single triple addition
        self._save_graph()
        logger.info("Project Architect: Codebase indexing complete (%d nodes, %d edges)",
                    self.graph.number_of_nodes(), self.graph.number_of_edges())

    def _parse_python_file(self, file_path: Path, file_node: str):
        """Parse a Python file using AST and extract definitions."""
        with open(file_path, "r", encoding="utf-8-sig") as f:
            content = f.read()
            
        try:
            tree = ast.parse(content)
        except Exception as e:
            logger.warning(f"Failed to parse {file_path}: {e}")
            return
        
        # Traverse the top-level nodes of the module
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                class_node = f"Class: {node.name}"
                self.add_triple(file_node, "defines", class_node, subject_type="File", object_type="Class")
                
                # Check for inheritance
                for base in node.bases:
                    if isinstance(base, ast.Name):
                        self.add_triple(class_node, "inherits from", base.id, subject_type="Class", object_type="Class")
                    elif isinstance(base, ast.Attribute):
                        # Handle cases like 'models.Model'
                        base_name = f"{getattr(base.value, 'id', 'Unknown')}.{base.attr}"
                        self.add_triple(class_node, "inherits from", base_name, subject_type="Class", object_type="Class")
                
                # Functions inside class (methods)
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        func_node = f"Method: {node.name}.{item.name}"
                        self.add_triple(class_node, "defines", func_node, subject_type="Class", object_type="Function")
            
            elif isinstance(node, ast.FunctionDef):
                func_node = f"Function: {node.name}"
                self.add_triple(file_node, "defines", func_node, subject_type="File", object_type="Function")

            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.add_triple(file_node, "imports", alias.name, subject_type="File", object_type="Module")
                else:
                    if node.module:
                        self.add_triple(file_node, "imports", node.module, subject_type="File", object_type="Module")

    def get_architectural_insights(self) -> str:
        """Analyze the codebase graph for complexity or architectural patterns."""
        if self.graph.number_of_nodes() == 0:
            return ""
            
        code_nodes = [n for n, d in self.graph.nodes(data=True) if d.get("type") in ["File", "Class", "Function", "Method"]]
        if not code_nodes:
            return ""
            
        file_count = len([n for n, d in self.graph.nodes(data=True) if d.get("type") == "File"])
        class_count = len([n for n, d in self.graph.nodes(data=True) if d.get("type") == "Class"])
        func_count = len([n for n, d in self.graph.nodes(data=True) if d.get("type") in ["Function", "Method"]])
        
        insights = [
            f"Jarvis is currently tracking {file_count} files, {class_count} classes, and {func_count} functions/methods.",
        ]
        
        # Simple complexity heuristic: files with many definitions
        complexity_warnings = []
        for file_node in [n for n, d in self.graph.nodes(data=True) if d.get("type") == "File"]:
            defs = list(self.graph.successors(file_node))
            if len(defs) > 15:
                # Get the basename for readability
                name = str(file_node).split("/")[-1].split("\\")[-1]
                complexity_warnings.append(f"- {name} ({len(defs)} items): This file is handling a lot of responsibility and might be a candidate for modularization.")
        
        if complexity_warnings:
            insights.append("\nProject Architect Observations:")
            insights.extend(complexity_warnings[:3])
            
        return "[ARCHITECTURAL INSIGHTS]\n" + "\n".join(insights)

    def get_graph_context_for_prompt(self, max_edges: int = 50) -> str:
        """
        Convert the graph into a readable string for the LLM system prompt.
        If the graph is huge, we should ideally only return sub-graphs related to the current topic.
        For now, we return the core ego graph around the USER.
        """
        if self.graph.number_of_edges() == 0:
            return ""
            
        context_lines = []
        edge_count = 0
        
        # Try to prioritize facts directly connected to the USER
        if self.graph.has_node("USER"):
            for u, v, data in self.graph.edges(data=True):
                if u == "USER" or v == "USER":
                    rel = data.get("relation", "is related to")
                    context_lines.append(f"- {u} {rel} {v}")
                    edge_count += 1
                    if edge_count >= max_edges:
                        break
                        
        # Add other facts if we have room
        if edge_count < max_edges:
            for u, v, data in self.graph.edges(data=True):
                if u != "USER" and v != "USER":
                    rel = data.get("relation", "is related to")
                    context_lines.append(f"- {u} {rel} {v}")
                    edge_count += 1
                    if edge_count >= max_edges:
                        break
                        
        if not context_lines:
            return ""
            
        return "[KNOWLEDGE GRAPH]\n" + "\n".join(context_lines)

    def search_entities(self, query: str) -> List[str]:
        """Use LLM to identify main entities in a user query for graph lookup."""
        prompt = f"""
        Identify the main entities (people, places, topics, things) in this user query.
        Return ONLY a JSON list of strings. No explanation.
        If no distinct entities, return [].
        
        Example Query: "Tell me about Alex's coffee preference"
        Output: ["Alex", "coffee"]
        
        Query: "{query}"
        """
        try:
            resp = self.groq_service.background_completion(
                system=prompt, user=query, model_task="fast"
            )
            match = re.search(r'\[.*\]', resp.replace('\n', ' '))
            if match:
                entities = json.loads(match.group(0))
                return [str(e).strip() for e in entities if str(e).strip()]
        except:
            pass
        return []

    def get_related_context(self, entities: List[str], depth: int = 1) -> str:
        """Find neighbors of the given entities within N hops."""
        if not entities or self.graph.number_of_nodes() == 0:
            return ""
            
        relevant_edges = set()
        
        # Helper to find neighbors regardless of direction
        for entity in entities:
            # Case-insensitive matching attempt
            matches = [n for n in self.graph.nodes() if str(n).lower() == str(entity).lower()]
            for match in matches:
                # Get local subgraph
                sub = nx.ego_graph(self.graph.to_undirected(), match, radius=depth)
                for u, v in sub.edges():
                    # Map back to directed edges
                    if self.graph.has_edge(u, v):
                        relevant_edges.add((u, v, self.graph.edges[u, v].get("relation", "")))
                    if self.graph.has_edge(v, u):
                        relevant_edges.add((v, u, self.graph.edges[v, u].get("relation", "")))

        if not relevant_edges:
            return ""
            
        lines = [f"- {u} {rel} {v}" for u, v, rel in relevant_edges]
        return "[RELATED CONNECTIONS]\n" + "\n".join(lines[:30])

    def find_deep_connections(self, entities: List[str]) -> str:
        """Look for paths between the specified entities."""
        if len(entities) < 2:
            return ""
            
        undirected = self.graph.to_undirected()
        findings = []
        
        # Check pairs
        import itertools
        for start, end in itertools.combinations(entities, 2):
            start_nodes = [n for n in self.graph.nodes() if str(n).lower() == str(start).lower()]
            end_nodes = [n for n in self.graph.nodes() if str(n).lower() == str(end).lower()]
            
            for s in start_nodes:
                for e in end_nodes:
                    try:
                        path = nx.shortest_path(undirected, s, e)
                        if 1 < len(path) <= 4: # Only interesting if they aren't the same node
                            # Build readable path
                            path_str = " -> ".join(path)
                            findings.append(f"Connection found: {path_str}")
                    except:
                        continue
        
        if not findings:
            return ""
            
        return "[DEEP REASONING PATHS]\n" + "\n".join(findings[:5])

    def generate_html_visualization(self, output_dir: Optional[Path] = None) -> str:
        """
        Use pyvis to generate an interactive HTML file of the graph.
        Returns the absolute path to the generated HTML file.
        """
        try:
            from pyvis.network import Network
        except ImportError:
            logger.error("pyvis is not installed. Run: pip install pyvis")
            return ""

        output_dir = output_dir or self.soul_dir
        output_file = str(output_dir / "graph.html")
        
        try:
            # Create network
            # notebook=False ensures it generates a standalone HTML page
            net = Network(height="750px", width="100%", bgcolor="#222222", font_color="white", directed=True)
            
            # Physics engine for bouncing/layout
            # Add better physics for large graphs
            net.set_options("""
            var options = {
              "physics": {
                "forceAtlas2Based": {
                  "gravitationalConstant": -50,
                  "centralGravity": 0.01,
                  "springLength": 100,
                  "springConstant": 0.08
                },
                "maxVelocity": 50,
                "solver": "forceAtlas2Based",
                "timestep": 0.35,
                "stabilization": { "iterations": 150 }
              },
              "edges": {
                "smooth": {
                  "type": "continuous",
                  "forceDirection": "none"
                },
                "arrows": {
                  "to": { "enabled": true, "scaleFactor": 0.5 }
                }
              }
            }
            """)
            
            for node, d in self.graph.nodes(data=True):
                node_type = d.get("type", "Entity")
                
                # Visual hierarchy based on type
                if node_type == "Person":
                    color = "#00ffcc" # Cyan
                    size = 25
                elif node_type == "Concept":
                    color = "#ff33cc" # Pink
                    size = 20
                elif node_type == "File":
                    color = "#40E0D0" # Turquoise
                    size = 22
                elif node_type == "Class":
                    color = "#EE82EE" # Violet
                    size = 25
                elif node_type == "Function" or node_type == "Method":
                    color = "#ADFF2F" # GreenYellow
                    size = 18
                elif node_type == "Module":
                    color = "#FFD700" # Gold
                    size = 22
                else:
                    color = "#ff9900" # Orange for generic entities
                    size = 15
                    
                net.add_node(node, label=node, color=color, size=size, title=f"Type: {node_type}")

            # Add edges
            for source, target, edge_attrs in self.graph.edges(data=True):
                relation = edge_attrs.get("relation", "")
                net.add_edge(source, target, title=relation, label=relation, color="#aaaaaa")

            # Save
            net.save_graph(output_file)
            logger.info("Generated graph visualization at %s", output_file)
            return output_file
            
        except Exception as e:
            logger.error("Failed to generate graph visualization: %s", e)
            return ""
