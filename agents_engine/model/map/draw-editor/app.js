/**
 * PR-City Interactive Grid Map Editor
 * Builds and exports `city.json` for Mesa 3.3 OrthogonalMooreGrid (`PRCityFactory`).
 *
 * Coordinate Convention (Unity Top-Down XZ Plane):
 * - X axis: Left (0, X_NEGATIVE) -> Right (width - 1, X_POSITIVE)
 * - Z axis: Bottom (0, Z_NEGATIVE) -> Top (height - 1, Z_POSITIVE)
 * - Diagram (city_map.png) Col/Row: Col = x + 1 (1..38), Row = height - z (1..54)
 */

const SIDES = ["Z_POSITIVE", "Z_NEGATIVE", "X_NEGATIVE", "X_POSITIVE"];
const CELL_TYPES = ["ROAD", "PAVEMENT", "CROSSWALK", "PARK", "BUILDING", "MEDIAN_STRIP"];

const CELL_COLORS = {
  ROAD: "#2e3440",
  PAVEMENT: "#5a6794",
  CROSSWALK: "#3b4252",
  PARK: "#f7df1e",
  BUILDING: "#00a8f3",
  MEDIAN_STRIP: "#111218",
};

// All 14 pavement border shapes from docs/architecture/pavement_shapes.png + None & All
const BORDER_PRESETS = [
  { title: "No Borders", borders: [] },
  { title: "All 4 Sides", borders: ["Z_POSITIVE", "Z_NEGATIVE", "X_NEGATIVE", "X_POSITIVE"] },
  // Top row of pavement_shapes.png
  { title: "U-Top (Left, Top, Right)", borders: ["X_NEGATIVE", "Z_POSITIVE", "X_POSITIVE"] },
  { title: "U-Left (Top, Left, Bottom)", borders: ["Z_POSITIVE", "X_NEGATIVE", "Z_NEGATIVE"] },
  { title: "Corner Top-Left", borders: ["Z_POSITIVE", "X_NEGATIVE"] },
  { title: "Corner Top-Right", borders: ["Z_POSITIVE", "X_POSITIVE"] },
  { title: "Corridor Vertical (Left & Right)", borders: ["X_NEGATIVE", "X_POSITIVE"] },
  { title: "Edge Top (Z_POSITIVE)", borders: ["Z_POSITIVE"] },
  { title: "Edge Left (X_NEGATIVE)", borders: ["X_NEGATIVE"] },
  // Bottom row of pavement_shapes.png
  { title: "U-Bottom (Left, Bottom, Right)", borders: ["X_NEGATIVE", "Z_NEGATIVE", "X_POSITIVE"] },
  { title: "U-Right (Top, Right, Bottom)", borders: ["Z_POSITIVE", "X_POSITIVE", "Z_NEGATIVE"] },
  { title: "Corner Bottom-Left", borders: ["Z_NEGATIVE", "X_NEGATIVE"] },
  { title: "Corner Bottom-Right", borders: ["Z_NEGATIVE", "X_POSITIVE"] },
  { title: "Corridor Horizontal (Top & Bottom)", borders: ["Z_POSITIVE", "Z_NEGATIVE"] },
  { title: "Edge Bottom (Z_NEGATIVE)", borders: ["Z_NEGATIVE"] },
  { title: "Edge Right (X_POSITIVE)", borders: ["X_POSITIVE"] },
];

const STORAGE_KEY = "prcity_draw_editor_state_v1";

// Application State
const state = {
  width: 38,
  height: 54,
  torus: true,
  zoom: 1.0,
  baseCellSize: 24,
  rulerSize: 34,
  rulerMode: "both", // 'both' | 'xz' | 'colrow'

  // Active Tool & Brush
  tool: "brush", // 'brush' | 'rect' | 'select' | 'edge' | 'flow' | 'picker'
  brushType: "ROAD",
  brushBorders: new Set(),
  brushRoadFlows: new Set(["Z_NEGATIVE"]),
  brushSingleFlow: "Z_POSITIVE",
  brushCwVehFlows: new Set(["Z_NEGATIVE"]),
  brushParkIndex: 1,
  brushParkAutoInc: true,
  brushParkCapacity: 5,

  applyType: true,
  applyBorders: true,
  applyFlow: true,
  rectPerimeterBorders: false,

  // Selection & Interaction
  selectedCoords: ["0,53"], // Set/Array of "x,z" keys
  hoverCell: null, // { x, z, edgeSide }
  isPointerDown: false,
  dragStartCell: null,
  dragCurrentCell: null,
  lastFlowDragCell: null,

  // Reference Map Overlay (city_map.png: 905x996, grid box sx=30, sy=93, sw=871, sh=896)
  overlayEnabled: false,
  overlayOpacity: 0.45,
  overlayImage: null,
  overlayCrop: { sx: 30, sy: 93, sw: 871, sh: 896 },

  // Grid cells indexed by `${x},${z}`
  cells: {},

  // Undo / Redo Stacks
  undoStack: [],
  redoStack: [],
};

// DOM References
const canvas = document.getElementById("grid-canvas");
const ctx = canvas.getContext("2d");

function coordKey(x, z) {
  return `${x},${z}`;
}

function parseKey(key) {
  const [x, z] = key.split(",").map(Number);
  return { x, z };
}

function createDefaultCell(x, z, type = "ROAD") {
  const base = {
    coordinate: [x, z],
    cell_type: type,
    borders: [],
  };
  if (type === "ROAD") {
    base.flow = [];
    base.vtl = null;
  } else if (type === "PAVEMENT") {
    base.flow = "Z_POSITIVE";
    base.ptl = null;
  } else if (type === "CROSSWALK") {
    base.pedestrian_flow = "X_POSITIVE";
    base.vehicular_flows = ["Z_NEGATIVE"];
    base.vtl = null;
  } else if (type === "PARK") {
    base.index = 1;
    base.capacity = 5;
  }
  return base;
}

function cloneCell(cell) {
  return JSON.parse(JSON.stringify(cell));
}

function initGrid(width, height, preserveExisting = false) {
  const nextCells = {};
  for (let x = 0; x < width; x++) {
    for (let z = 0; z < height; z++) {
      const k = coordKey(x, z);
      if (preserveExisting && state.cells[k]) {
        nextCells[k] = state.cells[k];
      } else {
        nextCells[k] = createDefaultCell(x, z, "ROAD");
      }
    }
  }
  state.width = width;
  state.height = height;
  state.cells = nextCells;
  state.selectedCoords = [coordKey(0, height - 1)];
}

// History Management
function pushHistory() {
  const snapshot = JSON.stringify({
    width: state.width,
    height: state.height,
    torus: state.torus,
    cells: state.cells,
  });
  if (state.undoStack.length > 0 && state.undoStack[state.undoStack.length - 1] === snapshot) {
    return;
  }
  state.undoStack.push(snapshot);
  if (state.undoStack.length > 40) state.undoStack.shift();
  state.redoStack = [];
  updateHistoryButtons();
}

function undo() {
  if (state.undoStack.length === 0) return;
  const current = JSON.stringify({
    width: state.width,
    height: state.height,
    torus: state.torus,
    cells: state.cells,
  });
  state.redoStack.push(current);
  const prev = JSON.parse(state.undoStack.pop());
  restoreSnapshot(prev);
  updateHistoryButtons();
}

function redo() {
  if (state.redoStack.length === 0) return;
  const current = JSON.stringify({
    width: state.width,
    height: state.height,
    torus: state.torus,
    cells: state.cells,
  });
  state.undoStack.push(current);
  const next = JSON.parse(state.redoStack.pop());
  restoreSnapshot(next);
  updateHistoryButtons();
}

function restoreSnapshot(snap) {
  state.width = snap.width;
  state.height = snap.height;
  state.torus = snap.torus;
  state.cells = snap.cells;
  document.getElementById("input-width").value = state.width;
  document.getElementById("input-height").value = state.height;
  document.getElementById("input-torus").checked = state.torus;
  resizeCanvas();
  syncInspector();
  updateStats();
  saveToLocalStorage();
}

function updateHistoryButtons() {
  document.getElementById("btn-undo").disabled = state.undoStack.length === 0;
  document.getElementById("btn-redo").disabled = state.redoStack.length === 0;
}

function saveToLocalStorage() {
  try {
    const payload = serializeCityJSON();
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch (e) {
    // Ignore quota errors
  }
}

function loadFromLocalStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return false;
    const data = JSON.parse(raw);
    if (data && data.width && data.height && Array.isArray(data.cells)) {
      importCityData(data, false);
      return true;
    }
  } catch (e) {
    console.warn("Could not load saved map from localStorage:", e);
  }
  return false;
}

// Reference Image Loader
function loadReferenceImage() {
  const img = new Image();
  img.onload = () => {
    state.overlayImage = img;
    render();
  };
  img.onerror = () => {
    if (!img.src.endsWith("../docs/architecture/city_map.png")) {
      img.src = "../docs/architecture/city_map.png";
    }
  };
  img.src = "../../../../docs/architecture/city_map.png";
}

// Canvas Sizing & Coordinate Conversion
function cellSize() {
  return Math.round(state.baseCellSize * state.zoom);
}

function resizeCanvas() {
  const cs = cellSize();
  const rs = state.rulerSize;
  const totalW = rs + state.width * cs + 1;
  const totalH = rs + state.height * cs + 1;

  const dpr = window.devicePixelRatio || 1;
  canvas.width = totalW * dpr;
  canvas.height = totalH * dpr;
  canvas.style.width = `${totalW}px`;
  canvas.style.height = `${totalH}px`;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  render();
}

/**
 * Converts canvas mouse event to grid cell `{ x, z, edgeSide }`.
 * Note: Visual top row is z = height - 1, visual bottom row is z = 0.
 */
function canvasEventToCell(evt) {
  const rect = canvas.getBoundingClientRect();
  const px = evt.clientX - rect.left - state.rulerSize;
  const py = evt.clientY - rect.top - state.rulerSize;
  const cs = cellSize();

  if (px < 0 || py < 0) return null;
  const colIdx = Math.floor(px / cs);
  const rowIdxFromTop = Math.floor(py / cs);
  if (colIdx < 0 || colIdx >= state.width || rowIdxFromTop < 0 || rowIdxFromTop >= state.height) {
    return null;
  }

  const x = colIdx;
  const z = state.height - 1 - rowIdxFromTop;

  // Sub-cell relative coordinates [0..1] to detect nearest edge for Border Edge Tool
  const relX = (px - colIdx * cs) / cs;
  const relY = (py - rowIdxFromTop * cs) / cs;

  const distTop = relY;
  const distBottom = 1 - relY;
  const distLeft = relX;
  const distRight = 1 - relX;
  const minDist = Math.min(distTop, distBottom, distLeft, distRight);

  let edgeSide = "Z_POSITIVE";
  if (minDist === distTop) edgeSide = "Z_POSITIVE";
  else if (minDist === distBottom) edgeSide = "Z_NEGATIVE";
  else if (minDist === distLeft) edgeSide = "X_NEGATIVE";
  else if (minDist === distRight) edgeSide = "X_POSITIVE";

  return { x, z, edgeSide };
}

// Rendering Engine
function render() {
  const cs = cellSize();
  const rs = state.rulerSize;
  const totalW = rs + state.width * cs + 1;
  const totalH = rs + state.height * cs + 1;

  ctx.clearRect(0, 0, totalW, totalH);

  // 1. Rulers background
  ctx.fillStyle = "#1a1b26";
  ctx.fillRect(0, 0, totalW, rs);
  ctx.fillRect(0, 0, rs, totalH);

  // Corner box
  ctx.strokeStyle = "#3b4261";
  ctx.strokeRect(0, 0, rs, rs);
  ctx.fillStyle = "#7aa2f7";
  ctx.font = "bold 9px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("X\\Z", rs / 2, rs / 2);

  // Column Rulers (Top)
  ctx.font = `${Math.max(9, Math.min(11, Math.floor(cs * 0.42)))}px sans-serif`;
  for (let x = 0; x < state.width; x++) {
    const cx = rs + x * cs + cs / 2;
    const isHovered = state.hoverCell && state.hoverCell.x === x;
    if (isHovered) {
      ctx.fillStyle = "#2f3549";
      ctx.fillRect(rs + x * cs, 0, cs, rs);
    }
    ctx.fillStyle = isHovered ? "#ffffff" : "#9aa5ce";
    if (state.rulerMode === "xz") {
      ctx.fillText(`${x}`, cx, rs / 2);
    } else if (state.rulerMode === "colrow") {
      ctx.fillText(`${x + 1}`, cx, rs / 2);
    } else {
      ctx.fillStyle = isHovered ? "#fff" : "#7aa2f7";
      ctx.fillText(`${x + 1}`, cx, rs * 0.34);
      ctx.fillStyle = "#565f89";
      ctx.fillText(`x${x}`, cx, rs * 0.74);
    }
  }

  // Row Rulers (Left)
  for (let rowTop = 0; rowTop < state.height; rowTop++) {
    const z = state.height - 1 - rowTop;
    const diagramRow = rowTop + 1;
    const cy = rs + rowTop * cs + cs / 2;
    const isHovered = state.hoverCell && state.hoverCell.z === z;
    if (isHovered) {
      ctx.fillStyle = "#2f3549";
      ctx.fillRect(0, rs + rowTop * cs, rs, cs);
    }
    ctx.fillStyle = isHovered ? "#ffffff" : "#9aa5ce";
    if (state.rulerMode === "xz") {
      ctx.fillText(`${z}`, rs / 2, cy);
    } else if (state.rulerMode === "colrow") {
      ctx.fillText(`${diagramRow}`, rs / 2, cy);
    } else {
      ctx.fillStyle = isHovered ? "#fff" : "#7aa2f7";
      ctx.fillText(`${diagramRow}`, rs * 0.32, cy);
      ctx.fillStyle = "#565f89";
      ctx.fillText(`z${z}`, rs * 0.74, cy);
    }
  }

  // 2. Cells Pass
  for (let x = 0; x < state.width; x++) {
    for (let z = 0; z < state.height; z++) {
      const rowTop = state.height - 1 - z;
      const px = rs + x * cs;
      const py = rs + rowTop * cs;
      const cell = state.cells[coordKey(x, z)];
      if (!cell) continue;

      drawCellBase(ctx, cell, px, py, cs);
    }
  }

  // 3. Optional Reference Image Overlay (`city_map.png`)
  if (state.overlayEnabled && state.overlayImage) {
    ctx.save();
    ctx.globalAlpha = state.overlayOpacity;
    const { sx, sy, sw, sh } = state.overlayCrop;
    ctx.drawImage(
      state.overlayImage,
      sx,
      sy,
      sw,
      sh,
      rs,
      rs,
      state.width * cs,
      state.height * cs
    );
    ctx.restore();
  }

  // 4. Grid Lines, Flows, Badges & Custom Cell Borders Pass
  for (let x = 0; x < state.width; x++) {
    for (let z = 0; z < state.height; z++) {
      const rowTop = state.height - 1 - z;
      const px = rs + x * cs;
      const py = rs + rowTop * cs;
      const cell = state.cells[coordKey(x, z)];
      if (!cell) continue;

      // Subtle grid hairlines
      ctx.strokeStyle = "rgba(255, 255, 255, 0.08)";
      ctx.lineWidth = 1;
      ctx.strokeRect(px + 0.5, py + 0.5, cs, cs);

      // Cell Flows, Park Index, VTL/PTL
      drawCellDetails(ctx, cell, px, py, cs);

      // Cell Borders (Set[Side])
      drawCellBorders(ctx, cell.borders, px, py, cs);
    }
  }

  // 5. Selection & Drag Rect Highlights
  const selectedSet = new Set(state.selectedCoords);
  ctx.save();
  ctx.strokeStyle = "#bb9af7";
  ctx.lineWidth = 2;
  for (const key of selectedSet) {
    const { x, z } = parseKey(key);
    if (x < 0 || x >= state.width || z < 0 || z >= state.height) continue;
    const rowTop = state.height - 1 - z;
    const px = rs + x * cs;
    const py = rs + rowTop * cs;
    ctx.strokeRect(px + 1.5, py + 1.5, cs - 3, cs - 3);
  }
  ctx.restore();

  // Drag box preview for 'rect' or 'select'
  if (state.isPointerDown && state.dragStartCell && state.dragCurrentCell && (state.tool === "rect" || state.tool === "select")) {
    const minX = Math.min(state.dragStartCell.x, state.dragCurrentCell.x);
    const maxX = Math.max(state.dragStartCell.x, state.dragCurrentCell.x);
    const minZ = Math.min(state.dragStartCell.z, state.dragCurrentCell.z);
    const maxZ = Math.max(state.dragStartCell.z, state.dragCurrentCell.z);

    const topRow = state.height - 1 - maxZ;
    const px = rs + minX * cs;
    const py = rs + topRow * cs;
    const w = (maxX - minX + 1) * cs;
    const h = (maxZ - minZ + 1) * cs;

    ctx.save();
    ctx.fillStyle = state.tool === "rect" ? "rgba(122, 162, 247, 0.25)" : "rgba(187, 154, 247, 0.2)";
    ctx.strokeStyle = state.tool === "rect" ? "#7aa2f7" : "#bb9af7";
    ctx.lineWidth = 2;
    ctx.fillRect(px, py, w, h);
    ctx.strokeRect(px, py, w, h);
    ctx.restore();
  }

  // Hover highlight (and Edge preview when in 'edge' tool)
  if (state.hoverCell) {
    const { x, z, edgeSide } = state.hoverCell;
    const rowTop = state.height - 1 - z;
    const px = rs + x * cs;
    const py = rs + rowTop * cs;

    if (state.tool === "edge") {
      ctx.save();
      ctx.strokeStyle = "#ff9e64";
      ctx.lineWidth = Math.max(3, cs * 0.16);
      drawSingleEdgeLine(ctx, edgeSide, px, py, cs);
      ctx.restore();
    } else {
      ctx.save();
      ctx.strokeStyle = "rgba(255, 255, 255, 0.6)";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(px + 1, py + 1, cs - 2, cs - 2);
      ctx.restore();
    }
  }
}

function drawCellBase(ctx, cell, px, py, cs) {
  ctx.fillStyle = CELL_COLORS[cell.cell_type] || "#2e3440";
  ctx.fillRect(px, py, cs, cs);

  if (cell.cell_type === "CROSSWALK") {
    // Zebra stripes
    ctx.fillStyle = "rgba(224, 175, 104, 0.72)";
    const stripeCount = 4;
    const stripeH = cs / (stripeCount * 2);
    for (let i = 0; i < stripeCount; i++) {
      ctx.fillRect(px + 2, py + (i * 2 + 0.5) * stripeH, cs - 4, stripeH);
    }
  } else if (cell.cell_type === "PAVEMENT") {
    // Subtle inner sidewalk tile inset
    ctx.strokeStyle = "rgba(255, 255, 255, 0.12)";
    ctx.lineWidth = 1;
    ctx.strokeRect(px + 2, py + 2, cs - 4, cs - 4);
  }
}

function drawCellDetails(ctx, cell, px, py, cs) {
  const cx = px + cs / 2;
  const cy = py + cs / 2;

  if (cell.cell_type === "PARK") {
    ctx.fillStyle = "#111218";
    ctx.font = `bold ${Math.max(9, Math.floor(cs * 0.48))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(cell.index ?? 1), cx, cy);
  } else if (cell.cell_type === "ROAD") {
    const flows = Array.isArray(cell.flow) ? cell.flow : [];
    for (const side of flows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.34, side, "#9ece6a", 1.6);
    }
    if (cell.vtl && cell.vtl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.vtl, "V");
    }
  } else if (cell.cell_type === "PAVEMENT") {
    if (cell.flow) {
      drawFlowArrow(ctx, cx, cy, cs * 0.3, cell.flow, "#e0e7ff", 1.5);
    }
    if (cell.ptl && cell.ptl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.ptl, "P");
    }
  } else if (cell.cell_type === "CROSSWALK") {
    const vehFlows = Array.isArray(cell.vehicular_flows)
      ? cell.vehicular_flows
      : cell.vehicular_flow
      ? [cell.vehicular_flow]
      : [];
    for (const vSide of vehFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.34, vSide, "#7dcfff", 1.5);
    }
    if (cell.pedestrian_flow) {
      drawFlowArrow(ctx, cx, cy, cs * 0.24, cell.pedestrian_flow, "#ffffff", 1.4);
    }
    if (cell.vtl && cell.vtl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.vtl, "V");
    }
  }
}

function drawFlowArrow(ctx, cx, cy, radius, side, color, lineWidth = 1.5) {
  let dx = 0;
  let dy = 0;
  if (side === "X_POSITIVE") dx = 1;
  else if (side === "X_NEGATIVE") dx = -1;
  else if (side === "Z_POSITIVE") dy = -1; // Z+ is Top on canvas
  else if (side === "Z_NEGATIVE") dy = 1;  // Z- is Bottom on canvas
  else return;

  const x1 = cx - dx * radius * 0.65;
  const y1 = cy - dy * radius * 0.65;
  const x2 = cx + dx * radius * 0.75;
  const y2 = cy + dy * radius * 0.75;

  ctx.save();
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();

  // Arrowhead
  const headLen = Math.max(3.5, radius * 0.55);
  const angle = Math.atan2(y2 - y1, x2 - x1);
  ctx.beginPath();
  ctx.moveTo(x2, y2);
  ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
  ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function drawTrafficLightBadge(ctx, px, py, cs, tl, labelChar) {
  const lightColors = {
    GREEN: "#4ade80",
    YELLOW: "#facc15",
    RED: "#f87171",
  };
  const r = Math.max(4, cs * 0.22);
  const bx = px + cs - r - 2;
  const by = py + r + 2;

  ctx.save();
  ctx.fillStyle = lightColors[tl.light] || "#4ade80";
  ctx.strokeStyle = "#111218";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(bx, by, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  if (cs >= 18) {
    ctx.fillStyle = "#111218";
    ctx.font = `bold ${Math.max(7, Math.floor(r * 1.25))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(labelChar, bx, by);
  }
  ctx.restore();
}

function drawCellBorders(ctx, borders, px, py, cs) {
  if (!Array.isArray(borders) || borders.length === 0) return;
  ctx.save();
  ctx.strokeStyle = "#f7768e";
  ctx.lineWidth = Math.max(2.2, cs * 0.12);
  ctx.lineCap = "square";
  for (const side of borders) {
    drawSingleEdgeLine(ctx, side, px, py, cs);
  }
  ctx.restore();
}

function drawSingleEdgeLine(ctx, side, px, py, cs) {
  const pad = 1;
  ctx.beginPath();
  if (side === "Z_POSITIVE") {
    ctx.moveTo(px + pad, py + pad);
    ctx.lineTo(px + cs - pad, py + pad);
  } else if (side === "Z_NEGATIVE") {
    ctx.moveTo(px + pad, py + cs - pad);
    ctx.lineTo(px + cs - pad, py + cs - pad);
  } else if (side === "X_NEGATIVE") {
    ctx.moveTo(px + pad, py + pad);
    ctx.lineTo(px + pad, py + cs - pad);
  } else if (side === "X_POSITIVE") {
    ctx.moveTo(px + cs - pad, py + pad);
    ctx.lineTo(px + cs - pad, py + cs - pad);
  }
  ctx.stroke();
}

// Applying Brush / Edits to Cells
function applyBrushToCell(x, z) {
  const key = coordKey(x, z);
  const cell = state.cells[key];
  if (!cell) return;

  if (state.applyType) {
    const newType = state.brushType;
    if (cell.cell_type !== newType) {
      cell.cell_type = newType;
      // Initialize type-specific defaults when switching type
      if (newType === "ROAD") {
        cell.flow = Array.from(state.brushRoadFlows);
        cell.vtl = cell.vtl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PAVEMENT") {
        cell.flow = state.brushSingleFlow;
        cell.ptl = cell.ptl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "CROSSWALK") {
        cell.pedestrian_flow = state.brushSingleFlow;
        cell.vehicular_flows = Array.from(state.brushCwVehFlows);
        cell.vtl = cell.vtl || null;
        delete cell.vehicular_flow;
        delete cell.flow;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PARK") {
        cell.index = state.brushParkIndex;
        cell.capacity = state.brushParkCapacity;
        if (state.brushParkAutoInc) {
          state.brushParkIndex += 1;
          document.getElementById("brush-park-index").value = state.brushParkIndex;
        }
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.ptl;
      } else {
        // BUILDING or MEDIAN_STRIP
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      }
    } else if (newType === "PARK" && state.applyType) {
      cell.index = state.brushParkIndex;
      cell.capacity = state.brushParkCapacity;
    }
  }

  if (state.applyBorders) {
    cell.borders = Array.from(state.brushBorders);
  }

  if (state.applyFlow) {
    if (cell.cell_type === "ROAD") {
      cell.flow = Array.from(state.brushRoadFlows);
    } else if (cell.cell_type === "PAVEMENT") {
      cell.flow = state.brushSingleFlow;
    } else if (cell.cell_type === "CROSSWALK") {
      cell.pedestrian_flow = state.brushSingleFlow;
      cell.vehicular_flows = Array.from(state.brushCwVehFlows);
    }
  }
}

function toggleCellEdgeBorder(x, z, side) {
  const cell = state.cells[coordKey(x, z)];
  if (!cell) return;
  const set = new Set(cell.borders || []);
  if (set.has(side)) set.delete(side);
  else set.add(side);
  cell.borders = Array.from(set);
}

function pickCellToBrush(x, z) {
  const cell = state.cells[coordKey(x, z)];
  if (!cell) return;
  setBrushType(cell.cell_type);
  state.brushBorders = new Set(cell.borders || []);
  if (cell.cell_type === "ROAD") {
    state.brushRoadFlows = new Set(cell.flow || []);
  } else if (cell.cell_type === "PAVEMENT") {
    state.brushSingleFlow = cell.flow || "Z_POSITIVE";
  } else if (cell.cell_type === "CROSSWALK") {
    state.brushSingleFlow = cell.pedestrian_flow || "X_POSITIVE";
    const vFlows = Array.isArray(cell.vehicular_flows)
      ? cell.vehicular_flows
      : cell.vehicular_flow
      ? [cell.vehicular_flow]
      : ["Z_NEGATIVE"];
    state.brushCwVehFlows = new Set(vFlows);
  } else if (cell.cell_type === "PARK") {
    state.brushParkIndex = cell.index || 1;
    state.brushParkCapacity = cell.capacity || 5;
    document.getElementById("brush-park-index").value = state.brushParkIndex;
    document.getElementById("brush-park-capacity").value = state.brushParkCapacity;
  }
  syncBrushWidgets();
  setStatusMessage(`Picked configuration from (${x}, ${z}) [${cell.cell_type}]`);
}

// Pointer Events on Canvas
canvas.addEventListener("mousedown", (evt) => {
  if (evt.button !== 0) return;
  const hit = canvasEventToCell(evt);
  if (!hit) return;

  state.isPointerDown = true;
  state.dragStartCell = hit;
  state.dragCurrentCell = hit;

  if (state.tool === "brush") {
    pushHistory();
    applyBrushToCell(hit.x, hit.z);
    state.selectedCoords = [coordKey(hit.x, hit.z)];
    syncInspector();
    updateStats();
    render();
  } else if (state.tool === "edge") {
    pushHistory();
    toggleCellEdgeBorder(hit.x, hit.z, hit.edgeSide);
    state.selectedCoords = [coordKey(hit.x, hit.z)];
    syncInspector();
    render();
  } else if (state.tool === "picker") {
    pickCellToBrush(hit.x, hit.z);
    state.selectedCoords = [coordKey(hit.x, hit.z)];
    syncInspector();
    render();
  } else if (state.tool === "flow") {
    pushHistory();
    state.lastFlowDragCell = hit;
    state.selectedCoords = [coordKey(hit.x, hit.z)];
    syncInspector();
    render();
  } else if (state.tool === "select") {
    const key = coordKey(hit.x, hit.z);
    if (evt.shiftKey) {
      const set = new Set(state.selectedCoords);
      if (set.has(key) && set.size > 1) set.delete(key);
      else set.add(key);
      state.selectedCoords = Array.from(set);
    } else {
      state.selectedCoords = [key];
    }
    syncInspector();
    render();
  } else if (state.tool === "rect") {
    render();
  }
});

window.addEventListener("mousemove", (evt) => {
  const hit = canvasEventToCell(evt);
  state.hoverCell = hit;

  if (hit) {
    const diagramCol = hit.x + 1;
    const diagramRow = state.height - hit.z;
    document.getElementById("status-hover").innerHTML =
      `Hover: <strong>(${hit.x}, ${hit.z})</strong> &bull; Col ${diagramCol}, Row ${diagramRow}`;
  } else {
    document.getElementById("status-hover").innerHTML = `Hover: <strong>(--, --)</strong>`;
  }

  if (!state.isPointerDown || !hit) {
    render();
    return;
  }

  const prevDrag = state.dragCurrentCell;
  state.dragCurrentCell = hit;

  if (state.tool === "brush") {
    if (!prevDrag || prevDrag.x !== hit.x || prevDrag.z !== hit.z) {
      applyBrushToCell(hit.x, hit.z);
      state.selectedCoords = [coordKey(hit.x, hit.z)];
      syncInspector();
      updateStats();
    }
  } else if (state.tool === "flow" && state.lastFlowDragCell) {
    const dx = hit.x - state.lastFlowDragCell.x;
    const dz = hit.z - state.lastFlowDragCell.z;
    if (Math.abs(dx) + Math.abs(dz) === 1) {
      let inferredSide = "Z_POSITIVE";
      if (dx === 1) inferredSide = "X_POSITIVE";
      else if (dx === -1) inferredSide = "X_NEGATIVE";
      else if (dz === 1) inferredSide = "Z_POSITIVE";
      else if (dz === -1) inferredSide = "Z_NEGATIVE";

      applyDirectedFlowToCell(state.lastFlowDragCell.x, state.lastFlowDragCell.z, inferredSide);
      applyDirectedFlowToCell(hit.x, hit.z, inferredSide);
      state.lastFlowDragCell = hit;
      state.selectedCoords = [coordKey(hit.x, hit.z)];
      syncInspector();
    }
  }
  render();
});

window.addEventListener("mouseup", () => {
  if (!state.isPointerDown) return;
  state.isPointerDown = false;

  if (state.dragStartCell && state.dragCurrentCell) {
    const minX = Math.min(state.dragStartCell.x, state.dragCurrentCell.x);
    const maxX = Math.max(state.dragStartCell.x, state.dragCurrentCell.x);
    const minZ = Math.min(state.dragStartCell.z, state.dragCurrentCell.z);
    const maxZ = Math.max(state.dragStartCell.z, state.dragCurrentCell.z);

    if (state.tool === "rect") {
      pushHistory();
      const newlySelected = [];
      for (let z = maxZ; z >= minZ; z--) {
        for (let x = minX; x <= maxX; x++) {
          applyBrushToCell(x, z);
          if (state.rectPerimeterBorders) {
            const perim = new Set(state.cells[coordKey(x, z)].borders || []);
            if (z === maxZ) perim.add("Z_POSITIVE");
            if (z === minZ) perim.add("Z_NEGATIVE");
            if (x === minX) perim.add("X_NEGATIVE");
            if (x === maxX) perim.add("X_POSITIVE");
            state.cells[coordKey(x, z)].borders = Array.from(perim);
          }
          newlySelected.push(coordKey(x, z));
        }
      }
      state.selectedCoords = newlySelected;
      syncInspector();
      updateStats();
    } else if (state.tool === "select") {
      if (minX !== maxX || minZ !== maxZ) {
        const newlySelected = [];
        for (let z = maxZ; z >= minZ; z--) {
          for (let x = minX; x <= maxX; x++) {
            newlySelected.push(coordKey(x, z));
          }
        }
        state.selectedCoords = newlySelected;
        syncInspector();
      }
    }
  }

  state.dragStartCell = null;
  state.dragCurrentCell = null;
  state.lastFlowDragCell = null;
  saveToLocalStorage();
  render();
});

function applyDirectedFlowToCell(x, z, side) {
  const cell = state.cells[coordKey(x, z)];
  if (!cell) return;
  if (cell.cell_type === "ROAD") {
    const set = new Set(cell.flow || []);
    set.add(side);
    cell.flow = Array.from(set);
  } else if (cell.cell_type === "PAVEMENT") {
    cell.flow = side;
  } else if (cell.cell_type === "CROSSWALK") {
    cell.pedestrian_flow = side;
  }
}

// Left Sidebar UI Wiring
function initLeftSidebar() {
  // 1. Tool buttons
  document.querySelectorAll("#tool-buttons .tool-btn").forEach((btn) => {
    btn.addEventListener("click", () => setTool(btn.dataset.tool));
  });

  document.getElementById("apply-type").addEventListener("change", (e) => {
    state.applyType = e.target.checked;
  });
  document.getElementById("apply-borders").addEventListener("change", (e) => {
    state.applyBorders = e.target.checked;
  });
  document.getElementById("apply-flow").addEventListener("change", (e) => {
    state.applyFlow = e.target.checked;
  });
  document.getElementById("rect-perimeter-borders").addEventListener("change", (e) => {
    state.rectPerimeterBorders = e.target.checked;
  });

  // 2. Cell Type Palette
  document.querySelectorAll("#cell-type-palette .palette-btn").forEach((btn) => {
    btn.addEventListener("click", () => setBrushType(btn.dataset.type));
  });

  // 3. Brush Border Widget
  document.querySelectorAll("#brush-border-widget .edge-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      if (state.brushBorders.has(side)) state.brushBorders.delete(side);
      else state.brushBorders.add(side);
      syncBrushWidgets();
    });
  });

  document.getElementById("btn-clear-brush-borders").addEventListener("click", () => {
    state.brushBorders.clear();
    syncBrushWidgets();
  });

  // Populate 16 Border Shape Presets
  const presetContainer = document.getElementById("border-shape-presets");
  BORDER_PRESETS.forEach((preset) => {
    const btn = document.createElement("button");
    btn.className = "shape-btn";
    btn.title = preset.title;
    const box = document.createElement("div");
    box.className = "shape-box";
    if (preset.borders.includes("Z_POSITIVE")) box.style.borderTop = "2.5px solid #f7768e";
    if (preset.borders.includes("Z_NEGATIVE")) box.style.borderBottom = "2.5px solid #f7768e";
    if (preset.borders.includes("X_NEGATIVE")) box.style.borderLeft = "2.5px solid #f7768e";
    if (preset.borders.includes("X_POSITIVE")) box.style.borderRight = "2.5px solid #f7768e";
    btn.appendChild(box);
    btn.addEventListener("click", () => {
      state.brushBorders = new Set(preset.borders);
      syncBrushWidgets();
    });
    presetContainer.appendChild(btn);
  });

  // 4. Brush Flow Compass
  document.querySelectorAll("#brush-flow-compass .compass-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      if (state.brushType === "ROAD") {
        if (state.brushRoadFlows.has(side)) state.brushRoadFlows.delete(side);
        else state.brushRoadFlows.add(side);
      } else {
        state.brushSingleFlow = side;
      }
      syncBrushWidgets();
    });
  });

  document.querySelectorAll("#road-flow-shortcuts .btn-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sc = btn.dataset.shortcut;
      if (sc === "v2") state.brushRoadFlows = new Set(["Z_POSITIVE", "Z_NEGATIVE"]);
      else if (sc === "h2") state.brushRoadFlows = new Set(["X_NEGATIVE", "X_POSITIVE"]);
      else if (sc === "all4") state.brushRoadFlows = new Set(SIDES);
      else if (sc === "none") state.brushRoadFlows = new Set();
      syncBrushWidgets();
    });
  });

  document.querySelectorAll("#brush-veh-flow-compass .compass-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      if (state.brushCwVehFlows.has(side)) state.brushCwVehFlows.delete(side);
      else state.brushCwVehFlows.add(side);
      syncBrushWidgets();
    });
  });

  document.getElementById("brush-park-index").addEventListener("change", (e) => {
    state.brushParkIndex = Math.max(1, parseInt(e.target.value, 10) || 1);
  });
  document.getElementById("brush-park-auto-inc").addEventListener("change", (e) => {
    state.brushParkAutoInc = e.target.checked;
  });
  document.getElementById("brush-park-capacity").addEventListener("change", (e) => {
    state.brushParkCapacity = Math.max(1, parseInt(e.target.value, 10) || 5);
  });
}

function setTool(toolName) {
  state.tool = toolName;
  document.querySelectorAll("#tool-buttons .tool-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tool === toolName);
  });
  document.getElementById("status-tool").innerHTML = `Tool: <strong>${toolName.toUpperCase()}</strong>`;
  render();
}

function setBrushType(type) {
  state.brushType = type;
  document.querySelectorAll("#cell-type-palette .palette-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.type === type);
  });
  syncBrushWidgets();
}

function syncBrushWidgets() {
  // Borders
  document.querySelectorAll("#brush-border-widget .edge-btn").forEach((btn) => {
    btn.classList.toggle("active", state.brushBorders.has(btn.dataset.side));
  });

  // Flow sections visibility based on brushType
  const primaryGroup = document.getElementById("brush-flow-primary-group");
  const secondaryGroup = document.getElementById("brush-flow-secondary-group");
  const parkGroup = document.getElementById("brush-park-group");
  const shortcuts = document.getElementById("road-flow-shortcuts");
  const flowLabel = document.getElementById("brush-flow-label");

  if (state.brushType === "ROAD") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.add("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.remove("hidden");
    flowLabel.textContent = "Road Vehicular Flow (Set[Side]):";
  } else if (state.brushType === "PAVEMENT") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.add("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.add("hidden");
    flowLabel.textContent = "Pavement Pedestrian Flow (Side):";
  } else if (state.brushType === "CROSSWALK") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.remove("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.add("hidden");
    flowLabel.textContent = "Crosswalk Pedestrian Flow (Side):";
  } else if (state.brushType === "PARK") {
    primaryGroup.classList.add("hidden");
    secondaryGroup.classList.add("hidden");
    parkGroup.classList.remove("hidden");
  } else {
    primaryGroup.classList.add("hidden");
    secondaryGroup.classList.add("hidden");
    parkGroup.classList.add("hidden");
  }

  // Compass active states
  document.querySelectorAll("#brush-flow-compass .compass-btn").forEach((btn) => {
    const side = btn.dataset.side;
    const isActive =
      state.brushType === "ROAD" ? state.brushRoadFlows.has(side) : state.brushSingleFlow === side;
    btn.classList.toggle("active", isActive);
  });

  document.querySelectorAll("#brush-veh-flow-compass .compass-btn").forEach((btn) => {
    btn.classList.toggle("active", state.brushCwVehFlows.has(btn.dataset.side));
  });
}

// Right Sidebar Inspector Wiring
function initRightInspector() {
  // Cell Type change on selected cells
  document.getElementById("insp-cell-type").addEventListener("change", (e) => {
    const newType = e.target.value;
    pushHistory();
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (!cell) continue;
      cell.cell_type = newType;
      if (newType === "ROAD") {
        cell.flow = Array.isArray(cell.flow) ? cell.flow : ["Z_NEGATIVE"];
        cell.vtl = cell.vtl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PAVEMENT") {
        cell.flow = typeof cell.flow === "string" ? cell.flow : "Z_POSITIVE";
        cell.ptl = cell.ptl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "CROSSWALK") {
        cell.pedestrian_flow = cell.pedestrian_flow || "X_POSITIVE";
        cell.vehicular_flows = Array.isArray(cell.vehicular_flows)
          ? cell.vehicular_flows
          : cell.vehicular_flow
          ? [cell.vehicular_flow]
          : ["Z_NEGATIVE"];
        cell.vtl = cell.vtl || null;
        delete cell.vehicular_flow;
        delete cell.flow;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PARK") {
        cell.index = cell.index || getNextFreeParkIndex();
        cell.capacity = cell.capacity || 5;
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.ptl;
      } else {
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  });

  // Inspector Border Toggles
  document.querySelectorAll("#insp-border-widget .edge-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      pushHistory();
      const firstCell = state.cells[state.selectedCoords[0]];
      const shouldAdd = !(firstCell && (firstCell.borders || []).includes(side));
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (!cell) continue;
        const set = new Set(cell.borders || []);
        if (shouldAdd) set.add(side);
        else set.delete(side);
        cell.borders = Array.from(set);
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

  document.getElementById("insp-clear-borders").addEventListener("click", () => {
    pushHistory();
    for (const key of state.selectedCoords) {
      if (state.cells[key]) state.cells[key].borders = [];
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  // Road flows & VTL
  document.querySelectorAll("#insp-road-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-road-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "ROAD") {
          cell.flow = [...checkedSides];
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

  const updateRoadVTLFromInspector = () => {
    pushHistory();
    const enabled = document.getElementById("insp-road-vtl-enabled").checked;
    const light = document.getElementById("insp-road-vtl-light").value;
    const direction = document.getElementById("insp-road-vtl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "ROAD") {
        cell.vtl = enabled ? { enabled: true, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-road-vtl-enabled").addEventListener("change", updateRoadVTLFromInspector);
  document.getElementById("insp-road-vtl-light").addEventListener("change", updateRoadVTLFromInspector);
  document.getElementById("insp-road-vtl-direction").addEventListener("change", updateRoadVTLFromInspector);

  // Pavement flow & PTL
  document.getElementById("insp-pavement-flow").addEventListener("change", (e) => {
    pushHistory();
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PAVEMENT") cell.flow = e.target.value;
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  const updatePTLFromInspector = () => {
    pushHistory();
    const enabled = document.getElementById("insp-ptl-enabled").checked;
    const light = document.getElementById("insp-ptl-light").value;
    const direction = document.getElementById("insp-ptl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PAVEMENT") {
        cell.ptl = enabled ? { enabled: true, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-ptl-enabled").addEventListener("change", updatePTLFromInspector);
  document.getElementById("insp-ptl-light").addEventListener("change", updatePTLFromInspector);
  document.getElementById("insp-ptl-direction").addEventListener("change", updatePTLFromInspector);

  // Crosswalk flows & VTL
  document.getElementById("insp-cw-ped-flow").addEventListener("change", (e) => {
    pushHistory();
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "CROSSWALK") cell.pedestrian_flow = e.target.value;
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  document.querySelectorAll("#insp-cw-veh-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-cw-veh-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "CROSSWALK") {
          cell.vehicular_flows = [...checkedSides];
          delete cell.vehicular_flow;
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

  const updateVTLFromInspector = () => {
    pushHistory();
    const enabled = document.getElementById("insp-vtl-enabled").checked;
    const light = document.getElementById("insp-vtl-light").value;
    const direction = document.getElementById("insp-vtl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "CROSSWALK") {
        cell.vtl = enabled ? { enabled: true, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-vtl-enabled").addEventListener("change", updateVTLFromInspector);
  document.getElementById("insp-vtl-light").addEventListener("change", updateVTLFromInspector);
  document.getElementById("insp-vtl-direction").addEventListener("change", updateVTLFromInspector);

  // Park index & capacity
  document.getElementById("insp-park-index").addEventListener("change", (e) => {
    pushHistory();
    const idx = Math.max(1, parseInt(e.target.value, 10) || 1);
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PARK") cell.index = idx;
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  document.getElementById("btn-next-park-idx").addEventListener("click", () => {
    pushHistory();
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PARK") {
        cell.index = getNextFreeParkIndex();
      }
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  document.getElementById("insp-park-capacity").addEventListener("change", (e) => {
    pushHistory();
    const cap = Math.max(1, parseInt(e.target.value, 10) || 5);
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PARK") cell.capacity = cap;
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });
}

function getNextFreeParkIndex() {
  const used = new Set();
  Object.values(state.cells).forEach((c) => {
    if (c.cell_type === "PARK" && typeof c.index === "number") {
      used.add(c.index);
    }
  });
  let idx = 1;
  while (used.has(idx)) idx++;
  return idx;
}

function syncInspector() {
  const count = state.selectedCoords.length;
  document.getElementById("inspector-badge").textContent = `${count} Selected`;
  document.getElementById("status-selection").innerHTML = `Selected: <strong>${count} cell${count === 1 ? "" : "s"}</strong>`;

  const primaryKey = state.selectedCoords[0];
  const cell = state.cells[primaryKey];
  if (!cell) return;

  const [x, z] = cell.coordinate;
  const col = x + 1;
  const row = state.height - z;

  if (count === 1) {
    document.getElementById("insp-xz").textContent = `(${x}, ${z})`;
    document.getElementById("insp-colrow").textContent = `Col ${col}, Row ${row}`;
  } else {
    document.getElementById("insp-xz").textContent = `(${x}, ${z}) + ${count - 1} more`;
    document.getElementById("insp-colrow").textContent = `Multi-selection (${count})`;
  }

  document.getElementById("insp-cell-type").value = cell.cell_type;

  // Borders
  const bSet = new Set(cell.borders || []);
  document.querySelectorAll("#insp-border-widget .edge-btn").forEach((btn) => {
    btn.classList.toggle("active", bSet.has(btn.dataset.side));
  });

  // Toggle contextual sections
  document.getElementById("insp-section-road").classList.toggle("hidden", cell.cell_type !== "ROAD");
  document.getElementById("insp-section-pavement").classList.toggle("hidden", cell.cell_type !== "PAVEMENT");
  document.getElementById("insp-section-crosswalk").classList.toggle("hidden", cell.cell_type !== "CROSSWALK");
  document.getElementById("insp-section-park").classList.toggle("hidden", cell.cell_type !== "PARK");

  if (cell.cell_type === "ROAD") {
    const fSet = new Set(cell.flow || []);
    document.querySelectorAll("#insp-road-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = fSet.has(chk.value);
    });
    const hasRoadVTL = Boolean(cell.vtl && cell.vtl.enabled !== false);
    document.getElementById("insp-road-vtl-enabled").checked = hasRoadVTL;
    document.getElementById("insp-road-vtl-fields").classList.toggle("hidden", !hasRoadVTL);
    if (hasRoadVTL) {
      document.getElementById("insp-road-vtl-light").value = cell.vtl.light || "GREEN";
      document.getElementById("insp-road-vtl-direction").value = cell.vtl.direction || "Z_POSITIVE";
    }
  } else if (cell.cell_type === "PAVEMENT") {
    document.getElementById("insp-pavement-flow").value = cell.flow || "Z_POSITIVE";
    const hasPTL = Boolean(cell.ptl && cell.ptl.enabled !== false);
    document.getElementById("insp-ptl-enabled").checked = hasPTL;
    document.getElementById("insp-ptl-fields").classList.toggle("hidden", !hasPTL);
    if (hasPTL) {
      document.getElementById("insp-ptl-light").value = cell.ptl.light || "GREEN";
      document.getElementById("insp-ptl-direction").value = cell.ptl.direction || "X_POSITIVE";
    }
  } else if (cell.cell_type === "CROSSWALK") {
    document.getElementById("insp-cw-ped-flow").value = cell.pedestrian_flow || "X_POSITIVE";
    const vFlows = Array.isArray(cell.vehicular_flows)
      ? cell.vehicular_flows
      : cell.vehicular_flow
      ? [cell.vehicular_flow]
      : [];
    const vfSet = new Set(vFlows);
    document.querySelectorAll("#insp-cw-veh-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = vfSet.has(chk.value);
    });
    const hasVTL = Boolean(cell.vtl && cell.vtl.enabled !== false);
    document.getElementById("insp-vtl-enabled").checked = hasVTL;
    document.getElementById("insp-vtl-fields").classList.toggle("hidden", !hasVTL);
    if (hasVTL) {
      document.getElementById("insp-vtl-light").value = cell.vtl.light || "GREEN";
      document.getElementById("insp-vtl-direction").value = cell.vtl.direction || "Z_POSITIVE";
    }
  } else if (cell.cell_type === "PARK") {
    document.getElementById("insp-park-index").value = cell.index ?? 1;
    document.getElementById("insp-park-capacity").value = cell.capacity ?? 5;
  }

  document.getElementById("json-cell-preview").textContent = JSON.stringify(formatCellForExport(cell), null, 2);
}

// Smart Auto-Border Helpers
function autoComputeBordersForCoords(coordKeys) {
  pushHistory();
  const neighborOffsets = [
    { side: "Z_POSITIVE", dx: 0, dz: 1 },
    { side: "Z_NEGATIVE", dx: 0, dz: -1 },
    { side: "X_POSITIVE", dx: 1, dz: 0 },
    { side: "X_NEGATIVE", dx: -1, dz: 0 },
  ];

  for (const key of coordKeys) {
    const cell = state.cells[key];
    if (!cell) continue;
    const [x, z] = cell.coordinate;
    const computed = new Set();

    for (const { side, dx, dz } of neighborOffsets) {
      const nx = x + dx;
      const nz = z + dz;
      if (nx < 0 || nx >= state.width || nz < 0 || nz >= state.height) {
        if (!state.torus) computed.add(side);
        continue;
      }
      const neighbor = state.cells[coordKey(nx, nz)];
      if (!neighbor) continue;

      // Add a border when touching an impassable obstacle or incompatible domain
      if (cell.cell_type === "PAVEMENT") {
        if (neighbor.cell_type !== "PAVEMENT" && neighbor.cell_type !== "CROSSWALK") {
          computed.add(side);
        }
      } else if (cell.cell_type === "ROAD") {
        if (neighbor.cell_type === "BUILDING" || neighbor.cell_type === "MEDIAN_STRIP" || neighbor.cell_type === "PAVEMENT") {
          computed.add(side);
        }
      } else if (cell.cell_type !== neighbor.cell_type) {
        computed.add(side);
      }
    }
    cell.borders = Array.from(computed);
  }

  syncInspector();
  saveToLocalStorage();
  render();
}

// Statistics & Validation
function updateStats() {
  const counts = {
    ROAD: 0,
    PAVEMENT: 0,
    CROSSWALK: 0,
    PARK: 0,
    BUILDING: 0,
    MEDIAN_STRIP: 0,
    VTL: 0,
    PTL: 0,
  };
  for (const cell of Object.values(state.cells)) {
    counts[cell.cell_type] = (counts[cell.cell_type] || 0) + 1;
    if ((cell.cell_type === "CROSSWALK" || cell.cell_type === "ROAD") && cell.vtl && cell.vtl.enabled !== false) {
      counts.VTL++;
    }
    if (cell.cell_type === "PAVEMENT" && cell.ptl && cell.ptl.enabled !== false) counts.PTL++;
  }

  const container = document.getElementById("map-stats");
  container.innerHTML = Object.entries(counts)
    .map(([k, v]) => `<div class="stat-item"><span>${k}</span><strong>${v}</strong></div>`)
    .join("");
}

function validateMap() {
  const issues = [];
  const parkIndices = new Map();

  for (const cell of Object.values(state.cells)) {
    const [x, z] = cell.coordinate;
    const loc = `(${x}, ${z}) [Col ${x + 1}, Row ${state.height - z}]`;
    if (cell.cell_type === "ROAD" && (!Array.isArray(cell.flow) || cell.flow.length === 0)) {
      issues.push(`ROAD cell at ${loc} has no vehicular flow direction assigned.`);
    }
    if (cell.cell_type === "PARK") {
      const idx = cell.index;
      if (parkIndices.has(idx)) {
        issues.push(`Duplicate PARK index #${idx} at ${loc} (already used at ${parkIndices.get(idx)}).`);
      } else {
        parkIndices.set(idx, loc);
      }
    }
  }
  return issues;
}

// Serialization & Import/Export
function formatCellForExport(cell) {
  const out = {
    coordinate: [cell.coordinate[0], cell.coordinate[1]],
    cell_type: cell.cell_type,
    borders: Array.from(new Set(cell.borders || [])),
  };

  if (cell.cell_type === "ROAD") {
    out.flow = Array.from(new Set(cell.flow || []));
    out.vtl =
      cell.vtl && cell.vtl.enabled !== false
        ? {
            enabled: true,
            direction: cell.vtl.direction || "Z_POSITIVE",
            light: cell.vtl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "PAVEMENT") {
    out.flow = cell.flow || "Z_POSITIVE";
    out.ptl =
      cell.ptl && cell.ptl.enabled !== false
        ? {
            enabled: true,
            direction: cell.ptl.direction || "X_POSITIVE",
            light: cell.ptl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "CROSSWALK") {
    out.pedestrian_flow = cell.pedestrian_flow || "X_POSITIVE";
    const vFlows = Array.isArray(cell.vehicular_flows)
      ? cell.vehicular_flows
      : cell.vehicular_flow
      ? [cell.vehicular_flow]
      : [];
    out.vehicular_flows = Array.from(new Set(vFlows));
    out.vtl =
      cell.vtl && cell.vtl.enabled !== false
        ? {
            enabled: true,
            direction: cell.vtl.direction || "Z_POSITIVE",
            light: cell.vtl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "PARK") {
    out.index = Number(cell.index ?? 1);
    out.capacity = Number(cell.capacity ?? 5);
  }
  return out;
}

function serializeCityJSON() {
  const cellsArray = [];
  for (let x = 0; x < state.width; x++) {
    for (let z = 0; z < state.height; z++) {
      const cell = state.cells[coordKey(x, z)];
      if (cell) {
        cellsArray.push(formatCellForExport(cell));
      }
    }
  }
  return {
    version: "1.0",
    width: state.width,
    height: state.height,
    torus: state.torus,
    cells: cellsArray,
  };
}

function importCityData(data, recordHistory = true) {
  if (recordHistory) pushHistory();
  const width = Math.max(1, parseInt(data.width, 10) || 38);
  const height = Math.max(1, parseInt(data.height, 10) || 54);
  const torus = data.torus !== undefined ? Boolean(data.torus) : true;

  initGrid(width, height, false);
  state.torus = torus;

  if (Array.isArray(data.cells)) {
    for (const raw of data.cells) {
      if (!Array.isArray(raw.coordinate) || raw.coordinate.length < 2) continue;
      const x = parseInt(raw.coordinate[0], 10);
      const z = parseInt(raw.coordinate[1], 10);
      if (x < 0 || x >= width || z < 0 || z >= height) continue;

      const cell = createDefaultCell(x, z, raw.cell_type || "ROAD");
      cell.borders = Array.isArray(raw.borders) ? raw.borders : [];
      if (cell.cell_type === "ROAD") {
        cell.flow = Array.isArray(raw.flow) ? raw.flow : raw.flow ? [raw.flow] : [];
        cell.vtl =
          raw.vtl && raw.vtl.enabled !== false
            ? {
                enabled: true,
                direction: raw.vtl.direction || "Z_POSITIVE",
                light: raw.vtl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "PAVEMENT") {
        cell.flow = raw.flow || "Z_POSITIVE";
        cell.ptl =
          raw.ptl && raw.ptl.enabled !== false
            ? {
                enabled: true,
                direction: raw.ptl.direction || "X_POSITIVE",
                light: raw.ptl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "CROSSWALK") {
        cell.pedestrian_flow = raw.pedestrian_flow || "X_POSITIVE";
        const rawVF = raw.vehicular_flows !== undefined ? raw.vehicular_flows : raw.vehicular_flow;
        cell.vehicular_flows = Array.isArray(rawVF) ? rawVF : rawVF ? [rawVF] : ["Z_NEGATIVE"];
        cell.vtl =
          raw.vtl && raw.vtl.enabled !== false
            ? {
                enabled: true,
                direction: raw.vtl.direction || "Z_POSITIVE",
                light: raw.vtl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "PARK") {
        cell.index = Number(raw.index ?? 1);
        cell.capacity = Number(raw.capacity ?? 5);
      }
      state.cells[coordKey(x, z)] = cell;
    }
  }

  document.getElementById("input-width").value = state.width;
  document.getElementById("input-height").value = state.height;
  document.getElementById("input-torus").checked = state.torus;
  resizeCanvas();
  syncInspector();
  updateStats();
  saveToLocalStorage();
}

// Top Toolbar & Modal Wiring
function initTopToolbar() {
  document.getElementById("btn-resize").addEventListener("click", () => {
    const w = Math.max(1, Math.min(200, parseInt(document.getElementById("input-width").value, 10) || 38));
    const h = Math.max(1, Math.min(200, parseInt(document.getElementById("input-height").value, 10) || 54));
    state.torus = document.getElementById("input-torus").checked;
    pushHistory();
    initGrid(w, h, true);
    resizeCanvas();
    syncInspector();
    updateStats();
    saveToLocalStorage();
    setStatusMessage(`Resized grid to ${w}x${h} (torus=${state.torus}).`);
  });

  document.getElementById("input-torus").addEventListener("change", (e) => {
    state.torus = e.target.checked;
    saveToLocalStorage();
  });

  document.getElementById("select-ruler-mode").addEventListener("change", (e) => {
    state.rulerMode = e.target.value;
    render();
  });

  const setZoom = (newZoom) => {
    state.zoom = Math.max(0.4, Math.min(2.5, newZoom));
    document.getElementById("zoom-label").textContent = `${Math.round(state.zoom * 100)}%`;
    resizeCanvas();
  };

  document.getElementById("btn-zoom-in").addEventListener("click", () => setZoom(state.zoom + 0.15));
  document.getElementById("btn-zoom-out").addEventListener("click", () => setZoom(state.zoom - 0.15));
  document.getElementById("btn-zoom-fit").addEventListener("click", () => {
    const container = document.getElementById("canvas-container");
    const availW = container.clientWidth - state.rulerSize - 56;
    const availH = container.clientHeight - state.rulerSize - 56;
    const scaleX = availW / (state.width * state.baseCellSize);
    const scaleY = availH / (state.height * state.baseCellSize);
    setZoom(Math.min(scaleX, scaleY));
  });

  document.getElementById("toggle-overlay").addEventListener("change", (e) => {
    state.overlayEnabled = e.target.checked;
    render();
  });

  document.getElementById("slider-overlay-opacity").addEventListener("input", (e) => {
    state.overlayOpacity = parseInt(e.target.value, 10) / 100;
    if (state.overlayEnabled) render();
  });

  document.getElementById("btn-undo").addEventListener("click", undo);
  document.getElementById("btn-redo").addEventListener("click", redo);

  document.getElementById("btn-auto-borders-sel").addEventListener("click", () => {
    autoComputeBordersForCoords(state.selectedCoords);
    setStatusMessage(`Auto-computed borders for ${state.selectedCoords.length} selected cell(s).`);
  });

  document.getElementById("btn-auto-borders-all").addEventListener("click", () => {
    autoComputeBordersForCoords(Object.keys(state.cells));
    setStatusMessage("Auto-computed borders for entire map.");
  });

  document.getElementById("btn-clear-map").addEventListener("click", () => {
    if (!confirm("Reset all cells in the grid back to default ROAD cells?")) return;
    pushHistory();
    initGrid(state.width, state.height, false);
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
    setStatusMessage("Map reset.");
  });

  // Validate Modal
  document.getElementById("btn-validate").addEventListener("click", () => {
    const issues = validateMap();
    const title = document.getElementById("modal-title");
    const body = document.getElementById("modal-body");
    document.getElementById("btn-modal-copy").classList.add("hidden");
    document.getElementById("btn-modal-download").classList.add("hidden");

    title.textContent = "Map Validation Report";
    if (issues.length === 0) {
      body.innerHTML = `<p style="color: #9ece6a; font-weight: 600;">&#10004; All ${state.width * state.height} cells passed validation with 0 warnings!</p>`;
    } else {
      body.innerHTML =
        `<p style="color: #e0af68; margin-bottom: 10px;">Found <strong>${issues.length}</strong> notice(s):</p>` +
        `<ul style="padding-left: 18px; max-height: 320px; overflow-y: auto;">` +
        issues.slice(0, 100).map((msg) => `<li style="margin-bottom: 4px;">${msg}</li>`).join("") +
        `</ul>`;
    }
    document.getElementById("modal-backdrop").classList.remove("hidden");
  });

  // Import JSON
  const fileInput = document.getElementById("file-import");
  document.getElementById("btn-import").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      try {
        const parsed = JSON.parse(ev.target.result);
        importCityData(parsed, true);
        setStatusMessage(`Imported ${file.name} (${state.width}x${state.height}).`);
      } catch (err) {
        alert(`Failed to parse JSON file: ${err.message}`);
      }
      fileInput.value = "";
    };
    reader.readAsText(file);
  });

  // Export city.json
  document.getElementById("btn-export").addEventListener("click", () => {
    const payload = serializeCityJSON();
    const jsonString = JSON.stringify(payload, null, 2);
    triggerDownload("city.json", jsonString);
    setStatusMessage(`Exported city.json (${payload.cells.length} cells).`);
  });

  // Modal close buttons
  const closeModal = () => document.getElementById("modal-backdrop").classList.add("hidden");
  document.getElementById("btn-modal-close").addEventListener("click", closeModal);
  document.getElementById("btn-modal-ok").addEventListener("click", closeModal);
}

function triggerDownload(filename, content) {
  const blob = new Blob([content], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function setStatusMessage(msg) {
  document.getElementById("status-message").textContent = msg;
}

// Keyboard Shortcuts
window.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT" || e.target.tagName === "TEXTAREA") {
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    if (e.shiftKey) redo();
    else undo();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
    e.preventDefault();
    redo();
    return;
  }

  const key = e.key.toLowerCase();
  if (key === "b") setTool("brush");
  else if (key === "r") setTool("rect");
  else if (key === "v") setTool("select");
  else if (key === "e") setTool("edge");
  else if (key === "f") setTool("flow");
  else if (key === "i") setTool("picker");
  else if (key === "1") setBrushType("ROAD");
  else if (key === "2") setBrushType("PAVEMENT");
  else if (key === "3") setBrushType("CROSSWALK");
  else if (key === "4") setBrushType("PARK");
  else if (key === "5") setBrushType("BUILDING");
  else if (key === "6") setBrushType("MEDIAN_STRIP");
});

// Bootstrap Application
function bootstrap() {
  initLeftSidebar();
  initRightInspector();
  initTopToolbar();
  loadReferenceImage();

  const restored = loadFromLocalStorage();
  if (!restored) {
    initGrid(38, 54, false);
  }
  syncBrushWidgets();
  resizeCanvas();
  syncInspector();
  updateStats();
}

bootstrap();
