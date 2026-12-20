import json
import os
import re
from pathlib import Path

import yaml
from neo4j import GraphDatabase


# Local Neo4j connection. Change these for your own local setup.
URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "xxxx")
YAML_FOLDER = Path(__file__).parent / "k8s-samples"


def load_yaml_files():
    """Read Kubernetes YAML documents from the sample folder."""
    resources = []

    for filepath in sorted(YAML_FOLDER.glob("*")):
        if filepath.suffix.lower() not in {".yaml", ".yml"}:
            continue

        with filepath.open("r", encoding="utf-8") as file:
            for resource in yaml.safe_load_all(file):
                if isinstance(resource, dict):
                    resources.append(resource)

    print(f"Discovered {len(resources)} YAML documents")
    return resources


def get_resource_details(resources):
    """Extract namespaces, Deployments and Services."""
    namespaces = set()
    deployments = []
    services = []

    for resource in resources:
        kind = resource.get("kind")
        metadata = resource.get("metadata") or {}
        name = metadata.get("name")
        namespace = metadata.get("namespace", "default")

        if not name:
            continue

        namespaces.add(namespace)

        if kind == "Deployment":
            spec = resource.get("spec") or {}
            template = spec.get("template") or {}
            pod_spec = template.get("spec") or {}
            labels = (template.get("metadata") or {}).get("labels") or {}
            containers = pod_spec.get("containers") or []

            deployment = {
                "name": name,
                "namespace": namespace,
                "labels": labels,
                "replicas": spec.get("replicas", 1),
                "images": [
                    container.get("image")
                    for container in containers
                    if container.get("image")
                ],
                "env": [
                    {
                        "name": env.get("name"),
                        "value": env.get("value"),
                    }
                    for container in containers
                    for env in (container.get("env") or [])
                    if env.get("value") is not None
                ],
            }
            deployments.append(deployment)

        elif kind == "Service":
            selector = (resource.get("spec") or {}).get("selector") or {}
            services.append({
                "name": name,
                "namespace": namespace,
                "selector": selector,
            })

    return namespaces, deployments, services


def create_graph(tx, namespaces, deployments, services):
    """Create namespace, Deployment and Service nodes."""
    for namespace in namespaces:
        tx.run(
            "MERGE (n:K8sNamespace {name: $name})",
            name=namespace,
        )

    for deployment in deployments:
        tx.run(
            """
            MERGE (d:K8sDeployment {name: $name, namespace: $namespace})
            SET d.images = $images,
                d.replicas = $replicas,
                d.pod_labels_json = $labels_json
            WITH d
            MATCH (n:K8sNamespace {name: $namespace})
            MERGE (d)-[:DEPLOYED_IN]->(n)
            """,
            name=deployment["name"],
            namespace=deployment["namespace"],
            images=deployment["images"],
            replicas=deployment["replicas"],
            labels_json=json.dumps(deployment["labels"]),
        )

    for service in services:
        tx.run(
            """
            MERGE (s:K8sService {name: $name, namespace: $namespace})
            SET s.selector_json = $selector_json
            WITH s
            MATCH (n:K8sNamespace {name: $namespace})
            MERGE (s)-[:DEPLOYED_IN]->(n)
            """,
            name=service["name"],
            namespace=service["namespace"],
            selector_json=json.dumps(service["selector"]),
        )


def create_service_relationships(tx, deployments, services):
    """Match Service selectors against Deployment pod-template labels."""
    for service in services:
        selector = service["selector"]
        if not selector:
            continue

        for deployment in deployments:
            if deployment["namespace"] != service["namespace"]:
                continue

            labels = deployment["labels"]
            matches = all(labels.get(key) == value for key, value in selector.items())

            if matches:
                tx.run(
                    """
                    MATCH (s:K8sService {name: $service, namespace: $namespace})
                    MATCH (d:K8sDeployment {name: $deployment, namespace: $namespace})
                    MERGE (s)-[:SELECTS]->(d)
                    """,
                    service=service["name"],
                    deployment=deployment["name"],
                    namespace=service["namespace"],
                )


def extract_service_name(value):
    """Extract a likely Kubernetes Service name from a plain env value."""
    if not isinstance(value, str):
        return None

    value = value.strip()
    if not value or "://" in value or "$(" in value:
        return None

    hostname = value.split("/")[0].split(":")[0]
    hostname = re.sub(r"\.svc(?:\.cluster\.local)?$", "", hostname)
    parts = hostname.split(".")

    # For service.namespace.svc.cluster.local, return service.
    return parts[0] if parts else None


def discover_application_dependencies(tx, deployments, services):
    """Infer dependencies when selected env values match known Services."""
    service_lookup = {
        (service["namespace"], service["name"])
        for service in services
    }

    relevant_words = ("HOST", "BROKER", "ENDPOINT", "SERVICE", "URL")

    for deployment in deployments:
        for env in deployment["env"]:
            env_name = env["name"] or ""
            if not any(word in env_name.upper() for word in relevant_words):
                continue

            target = extract_service_name(env["value"])
            namespace = deployment["namespace"]

            if not target or (namespace, target) not in service_lookup:
                continue

            tx.run(
                """
                MATCH (d:K8sDeployment {name: $deployment, namespace: $namespace})
                MATCH (s:K8sService {name: $service, namespace: $namespace})
                MERGE (d)-[r:DEPENDS_ON_SERVICE]->(s)
                SET r.discovery_method = 'environment_variable',
                    r.environment_variable = $env_name,
                    r.confidence = 'inferred'
                """,
                deployment=deployment["name"],
                namespace=namespace,
                service=target,
                env_name=env_name,
            )

            print(f"Inferred dependency: {deployment['name']} -> {target}")


def show_graph(tx):
    result = tx.run(
        """
        MATCH (a)-[r]->(b)
        WHERE a:K8sDeployment OR a:K8sService
        RETURN a.name AS source, type(r) AS relationship, b.name AS target
        ORDER BY source, relationship, target
        """
    )

    print("\n--- Discovered Kubernetes Graph ---")
    for record in result:
        print(
            f"{record['source']} --{record['relationship']}--> "
            f"{record['target']}"
        )


def main():
    if not YAML_FOLDER.exists():
        raise FileNotFoundError(f"YAML folder not found: {YAML_FOLDER}")

    resources = load_yaml_files()
    namespaces, deployments, services = get_resource_details(resources)

    print(f"Namespaces: {len(namespaces)}")
    print(f"Deployments: {len(deployments)}")
    print(f"Services: {len(services)}")

    driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))
    try:
        driver.verify_connectivity()
        print("Connected to Neo4j!")

        with driver.session() as session:
            session.execute_write(
                create_graph, namespaces, deployments, services
            )
            session.execute_write(
                create_service_relationships, deployments, services
            )
            session.execute_write(
                discover_application_dependencies, deployments, services
            )
            session.execute_read(show_graph)

        print("\nKubernetes discovery completed!")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
