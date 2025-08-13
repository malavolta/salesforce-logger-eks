#!/bin/bash

# Script para cargar imagen Docker en Kubernetes
# Detecta el tipo de cluster y carga la imagen apropiadamente

IMAGE_NAME="salesforcelogs-kubernetes-collector:latest"

echo "🔍 Detectando tipo de cluster Kubernetes..."

# Check if using kind
if command -v kind &> /dev/null && kind get clusters 2>/dev/null | grep -q .; then
    CLUSTER_NAME=$(kind get clusters | head -n 1)
    echo "📦 Cargando imagen en kind cluster: $CLUSTER_NAME"
    kind load docker-image $IMAGE_NAME --name $CLUSTER_NAME
    
# Check if using minikube
elif command -v minikube &> /dev/null && minikube status &>/dev/null; then
    echo "📦 Cargando imagen en minikube"
    minikube image load $IMAGE_NAME
    
# Check if using k3s/k3d
elif command -v k3d &> /dev/null && k3d cluster list 2>/dev/null | grep -q .; then
    CLUSTER_NAME=$(k3d cluster list | grep -v NAME | head -n 1 | awk '{print $1}')
    echo "📦 Cargando imagen en k3d cluster: $CLUSTER_NAME"
    k3d image import $IMAGE_NAME -c $CLUSTER_NAME
    
# Check if using Docker Desktop Kubernetes
elif kubectl config current-context | grep -q "docker-desktop"; then
    echo "📦 Docker Desktop detectado - la imagen ya debería estar disponible"
    echo "✅ No se requiere acción adicional"
    
# For remote clusters or custom setups
else
    echo "⚠️  No se detectó un cluster local conocido"
    echo ""
    echo "Para clusters remotos, necesitas:"
    echo "1. Pushear la imagen a un registry:"
    echo "   docker tag $IMAGE_NAME your-registry/$IMAGE_NAME"
    echo "   docker push your-registry/$IMAGE_NAME"
    echo ""
    echo "2. O para clusters con acceso SSH, exportar e importar:"
    echo "   docker save $IMAGE_NAME | ssh user@node 'docker load'"
    echo ""
    echo "3. Para tu cluster específico (IP 192.168.1.10):"
    echo "   docker save $IMAGE_NAME | ssh root@192.168.1.10 'docker load'"
fi

echo ""
echo "✅ Proceso completado"