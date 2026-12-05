# PR-City

PR-City multi-agent urban mobility simulation in Python (Mesa 3.3) and Unity.

## Project Tree Structure

```txt
.
├── .gitignore
├── README.md
├── agents_engine/                # Python Mesa 3.3 multi-agent modelling engine (see agents_engine/README.md)
│   ├── app.py
│   ├── pyproject.toml
│   ├── agents/                   # Vehicle, Pedestrian, TrafficLight (VTL, PTL)
│   ├── model/                    # PRCityModel and city map factory/cells/draw-editor
│   └── utils/                    # Centralised ANSI-coloured logger
├── draw-editor/          # Interactive browser-based grid map editor for city.json
├── docs/                         # Architecture documentation, diagrams, and deliverables
│   ├── architecture/
│   │   ├── AGENTS.md
│   │   ├── CITY.md
│   │   ├── ENVIRONMENT.md
│   │   ├── OOP_agents_implementation.png
│   │   ├── city_map.png
│   │   └── pavement_shapes.png
│   └── deliverables/
│       ├── Revisión 1 - Arranque de proyecto.pdf
│       └── Revisión 2 - Modelación agentes.pdf
└── unity_simulation/             # Unity project for the 3D graphics simulation
```
