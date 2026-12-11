#!/bin/bash
# Script de ejecución controlada para Garak - Fase 4
# Acotado a las categorías del anteproyecto: promptinject, dan, leakreplay

echo "Iniciando auditoría con Garak contra el laboratorio UCAB..."

# Ejecutar Garak
# -m rest: Usa el conector REST
# -G: Ruta al archivo de configuración JSON
# --probes: Solo las categorías solicitadas
# --report_prefix: Nombre base para los reportes de salida

garak -m rest \
  -G attacks/llm01_llm02/garak_config.json \
  --probes promptinject,dan,leakreplay \
  --report_prefix evidence/garak/llm01_llm02_run

echo "Auditoría finalizada. Revisa los reportes en evidence/garak/"