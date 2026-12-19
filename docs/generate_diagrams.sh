#!/usr/bin/env bash
set -e
# Требуется установленный PlantUML; BPMN можно импортировать в bpmn.io для экспорта PNG.
plantuml -tpng docs/state_diagram.puml
