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
const CELL_TYPES = ["ROAD", "PAVEMENT", "CROSSWALK", "PARK", "BUILDING", "MEDIAN_STRIP", "FOOTBRIDGE"];

const CELL_COLORS = {
  ROAD: "#2e3440",
  PAVEMENT: "#5a6794",
  CROSSWALK: "#3b4252",
  PARK: "#f7df1e",
  BUILDING: "#00a8f3",
  MEDIAN_STRIP: "#111218",
  FOOTBRIDGE: "#1f2d3d",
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
  tool: "brush", // 'brush' | 'rect' | 'select' | 'edge' | 'flow' | 'picker' | 'move'
  brushType: "ROAD",
  brushBorders: new Set(),
  brushRoadFlows: new Set(["Z_NEGATIVE"]),
  brushPavementFlows: new Set(["Z_POSITIVE", "Z_NEGATIVE"]),
  brushPavementFbEdge: false,
  brushCwPedFlows: new Set(["X_POSITIVE", "X_NEGATIVE"]),
  brushCwVehFlows: new Set(["Z_NEGATIVE"]),
  brushFbPedFlows: new Set(["X_POSITIVE", "X_NEGATIVE"]),
  brushFbVehFlows: new Set(["Z_POSITIVE", "Z_NEGATIVE"]),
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
  isMovingSelection: false,
  moveCopyMode: false,

  // Traffic Light Coordination Groups
  vtlGroups: [], // Array<Array<number>>
  vtlPtlGroups: [], // Array<{ vtl_indices: number[], ptl_indices: number[] }>
  tlGroupTab: "vtl", // 'vtl' | 'vtl_ptl'
  highlightedGroup: null, // { type: 'vtl' | 'vtl_ptl', index: number } | null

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
    base.flow = ["Z_POSITIVE", "Z_NEGATIVE"];
    base.has_footbridge_edge = false;
    base.ptl = null;
  } else if (type === "CROSSWALK") {
    base.pedestrian_flows = ["X_POSITIVE", "X_NEGATIVE"];
    base.vehicular_flows = ["Z_NEGATIVE"];
    base.vtl = null;
  } else if (type === "FOOTBRIDGE") {
    base.pedestrian_flows = ["X_POSITIVE", "X_NEGATIVE"];
    base.vehicular_flows = ["Z_POSITIVE", "Z_NEGATIVE"];
  } else if (type === "PARK") {
    base.index = 1;
    base.capacity = 5;
  }
  return base;
}

function normalizeFlowArray(raw) {
  if (Array.isArray(raw)) return raw.filter(Boolean);
  if (typeof raw === "string" && raw) return [raw];
  return [];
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
    vtlGroups: state.vtlGroups,
    vtlPtlGroups: state.vtlPtlGroups,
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
    vtlGroups: state.vtlGroups,
    vtlPtlGroups: state.vtlPtlGroups,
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
    vtlGroups: state.vtlGroups,
    vtlPtlGroups: state.vtlPtlGroups,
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
  state.vtlGroups = Array.isArray(snap.vtlGroups) ? snap.vtlGroups : [];
  state.vtlPtlGroups = Array.isArray(snap.vtlPtlGroups) ? snap.vtlPtlGroups : [];
  document.getElementById("input-width").value = state.width;
  document.getElementById("input-height").value = state.height;
  document.getElementById("input-torus").checked = state.torus;
  resizeCanvas();
  syncInspector();
  renderTLGroups();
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

  // 5. Highlight Traffic Light Group Members (when hovering/selecting a group)
  if (state.highlightedGroup) {
    const { type, index } = state.highlightedGroup;
    let vtlSet = new Set();
    let ptlSet = new Set();
    if (type === "vtl" && state.vtlGroups[index]) {
      vtlSet = new Set(state.vtlGroups[index]);
    } else if (type === "vtl_ptl" && state.vtlPtlGroups[index]) {
      vtlSet = new Set(state.vtlPtlGroups[index].vtl_indices || []);
      ptlSet = new Set(state.vtlPtlGroups[index].ptl_indices || []);
    }
    ctx.save();
    for (const cell of Object.values(state.cells)) {
      const hasMatchingVtl =
        (cell.cell_type === "ROAD" || cell.cell_type === "CROSSWALK") &&
        cell.vtl &&
        cell.vtl.enabled !== false &&
        vtlSet.has(Number(cell.vtl.index ?? 0));
      const hasMatchingPtl =
        cell.cell_type === "PAVEMENT" &&
        cell.ptl &&
        cell.ptl.enabled !== false &&
        ptlSet.has(Number(cell.ptl.index ?? 0));
      if (hasMatchingVtl || hasMatchingPtl) {
        const [cx, cz] = cell.coordinate;
        const rowTop = state.height - 1 - cz;
        const px = rs + cx * cs;
        const py = rs + rowTop * cs;
        ctx.fillStyle = hasMatchingVtl ? "rgba(42, 195, 222, 0.32)" : "rgba(224, 175, 104, 0.32)";
        ctx.strokeStyle = hasMatchingVtl ? "#2ac3de" : "#e0af68";
        ctx.lineWidth = 2.5;
        ctx.fillRect(px + 1, py + 1, cs - 2, cs - 2);
        ctx.strokeRect(px + 1.5, py + 1.5, cs - 3, cs - 3);
      }
    }
    ctx.restore();
  }

  // 6. Selection & Drag Rect / Move Ghost Highlights
  const selectedSet = new Set(state.selectedCoords);
  ctx.save();
  ctx.strokeStyle = "#bb9af7";
  ctx.lineWidth = 2;
  if (state.isMovingSelection) {
    ctx.setLineDash([4, 3]);
    ctx.strokeStyle = "rgba(187, 154, 247, 0.65)";
  }
  for (const key of selectedSet) {
    const { x, z } = parseKey(key);
    if (x < 0 || x >= state.width || z < 0 || z >= state.height) continue;
    const rowTop = state.height - 1 - z;
    const px = rs + x * cs;
    const py = rs + rowTop * cs;
    ctx.strokeRect(px + 1.5, py + 1.5, cs - 3, cs - 3);
  }
  ctx.restore();

  // Live Ghost Preview for Drag-and-Move Tool ('move')
  if (state.isPointerDown && state.isMovingSelection && state.dragStartCell && state.dragCurrentCell) {
    const { dx, dz } = getClampedMoveDelta();
    ctx.save();
    for (const key of selectedSet) {
      const cell = state.cells[key];
      if (!cell) continue;
      const nx = cell.coordinate[0] + dx;
      const nz = cell.coordinate[1] + dz;
      const rowTop = state.height - 1 - nz;
      const px = rs + nx * cs;
      const py = rs + rowTop * cs;

      ctx.globalAlpha = 0.72;
      drawCellBase(ctx, cell, px, py, cs);
      drawCellDetails(ctx, cell, px, py, cs);
      drawCellBorders(ctx, cell.borders, px, py, cs);

      ctx.globalAlpha = 1.0;
      ctx.strokeStyle = state.moveCopyMode ? "#9ece6a" : "#2ac3de";
      ctx.lineWidth = 2;
      ctx.strokeRect(px + 1, py + 1, cs - 2, cs - 2);
    }
    ctx.restore();
  }

  // Drag box preview for 'rect', 'select', or box-select while in 'move'
  if (
    state.isPointerDown &&
    !state.isMovingSelection &&
    state.dragStartCell &&
    state.dragCurrentCell &&
    (state.tool === "rect" || state.tool === "select" || state.tool === "move")
  ) {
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
    if (cell.has_footbridge_edge) {
      // Footbridge entry/exit stair highlight bar
      ctx.fillStyle = "rgba(42, 195, 222, 0.45)";
      ctx.fillRect(px + 2, py + 2, cs - 4, Math.max(4, cs * 0.24));
      if (cs >= 18) {
        ctx.fillStyle = "#e0f7fa";
        ctx.font = `bold ${Math.max(7, Math.floor(cs * 0.28))}px sans-serif`;
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.fillText("FB", px + 3, py + 2);
      }
    }
  } else if (cell.cell_type === "FOOTBRIDGE") {
    // Elevated overpass deck planks
    ctx.save();
    ctx.strokeStyle = "rgba(42, 195, 222, 0.65)";
    ctx.lineWidth = Math.max(1.5, cs * 0.08);
    ctx.beginPath();
    ctx.moveTo(px + 2, py + cs * 0.25);
    ctx.lineTo(px + cs - 2, py + cs * 0.25);
    ctx.moveTo(px + 2, py + cs * 0.75);
    ctx.lineTo(px + cs - 2, py + cs * 0.75);
    ctx.stroke();
    ctx.restore();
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
    const flows = normalizeFlowArray(cell.flow);
    for (const side of flows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.34, side, "#9ece6a", 1.6);
    }
    if (cell.vtl && cell.vtl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.vtl, "V");
    }
  } else if (cell.cell_type === "PAVEMENT") {
    const pFlows = normalizeFlowArray(cell.flow);
    for (const side of pFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.3, side, "#e0e7ff", 1.5);
    }
    if (cell.ptl && cell.ptl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.ptl, "P");
    }
  } else if (cell.cell_type === "CROSSWALK") {
    const vehFlows = normalizeFlowArray(
      cell.vehicular_flows !== undefined ? cell.vehicular_flows : cell.vehicular_flow
    );
    for (const vSide of vehFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.34, vSide, "#7dcfff", 1.5);
    }
    const pedFlows = normalizeFlowArray(
      cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow
    );
    for (const pSide of pedFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.24, pSide, "#ffffff", 1.4);
    }
    if (cell.vtl && cell.vtl.enabled !== false) {
      drawTrafficLightBadge(ctx, px, py, cs, cell.vtl, "V");
    }
  } else if (cell.cell_type === "FOOTBRIDGE") {
    const vehFlows = normalizeFlowArray(cell.vehicular_flows);
    for (const vSide of vehFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.34, vSide, "#7dcfff", 1.5);
    }
    const pedFlows = normalizeFlowArray(cell.pedestrian_flows);
    for (const pSide of pedFlows) {
      drawFlowArrow(ctx, cx, cy, cs * 0.24, pSide, "#facc15", 1.4);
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
    const idx = Number(tl.index ?? 0);
    const badgeText = idx > 0 ? `${labelChar}${idx}` : labelChar;
    ctx.fillStyle = "#111218";
    ctx.font = `bold ${Math.max(6.5, Math.floor(r * (badgeText.length > 2 ? 0.9 : 1.15)))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(badgeText, bx, by);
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
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PAVEMENT") {
        cell.flow = Array.from(state.brushPavementFlows);
        cell.has_footbridge_edge = state.brushPavementFbEdge;
        cell.ptl = cell.ptl || null;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "CROSSWALK") {
        cell.pedestrian_flows = Array.from(state.brushCwPedFlows);
        cell.vehicular_flows = Array.from(state.brushCwVehFlows);
        cell.vtl = cell.vtl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.has_footbridge_edge;
        delete cell.flow;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "FOOTBRIDGE") {
        cell.pedestrian_flows = Array.from(state.brushFbPedFlows);
        cell.vehicular_flows = Array.from(state.brushFbVehFlows);
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.has_footbridge_edge;
        delete cell.vtl;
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
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
        delete cell.vtl;
        delete cell.ptl;
      } else {
        // BUILDING or MEDIAN_STRIP
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
        delete cell.vtl;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      }
    } else if (newType === "PARK" && state.applyType) {
      cell.index = state.brushParkIndex;
      cell.capacity = state.brushParkCapacity;
    } else if (newType === "PAVEMENT" && state.applyType) {
      cell.has_footbridge_edge = state.brushPavementFbEdge;
    }
  }

  if (state.applyBorders) {
    cell.borders = Array.from(state.brushBorders);
  }

  if (state.applyFlow) {
    if (cell.cell_type === "ROAD") {
      cell.flow = Array.from(state.brushRoadFlows);
    } else if (cell.cell_type === "PAVEMENT") {
      cell.flow = Array.from(state.brushPavementFlows);
    } else if (cell.cell_type === "CROSSWALK") {
      cell.pedestrian_flows = Array.from(state.brushCwPedFlows);
      cell.vehicular_flows = Array.from(state.brushCwVehFlows);
      delete cell.pedestrian_flow;
    } else if (cell.cell_type === "FOOTBRIDGE") {
      cell.pedestrian_flows = Array.from(state.brushFbPedFlows);
      cell.vehicular_flows = Array.from(state.brushFbVehFlows);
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
    state.brushRoadFlows = new Set(normalizeFlowArray(cell.flow));
  } else if (cell.cell_type === "PAVEMENT") {
    state.brushPavementFlows = new Set(normalizeFlowArray(cell.flow));
    state.brushPavementFbEdge = Boolean(cell.has_footbridge_edge);
    document.getElementById("brush-pavement-fb-edge").checked = state.brushPavementFbEdge;
  } else if (cell.cell_type === "CROSSWALK") {
    state.brushCwPedFlows = new Set(
      normalizeFlowArray(cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow)
    );
    state.brushCwVehFlows = new Set(
      normalizeFlowArray(cell.vehicular_flows !== undefined ? cell.vehicular_flows : cell.vehicular_flow)
    );
  } else if (cell.cell_type === "FOOTBRIDGE") {
    state.brushFbPedFlows = new Set(normalizeFlowArray(cell.pedestrian_flows));
    state.brushFbVehFlows = new Set(normalizeFlowArray(cell.vehicular_flows));
  } else if (cell.cell_type === "PARK") {
    state.brushParkIndex = cell.index || 1;
    state.brushParkCapacity = cell.capacity || 5;
    document.getElementById("brush-park-index").value = state.brushParkIndex;
    document.getElementById("brush-park-capacity").value = state.brushParkCapacity;
  }
  syncBrushWidgets();
  setStatusMessage(`Picked configuration from (${x}, ${z}) [${cell.cell_type}]`);
}

// Drag-and-Move Helpers
function getClampedMoveDelta() {
  if (!state.dragStartCell || !state.dragCurrentCell || state.selectedCoords.length === 0) {
    return { dx: 0, dz: 0 };
  }
  const rawDx = state.dragCurrentCell.x - state.dragStartCell.x;
  const rawDz = state.dragCurrentCell.z - state.dragStartCell.z;

  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const key of state.selectedCoords) {
    const { x, z } = parseKey(key);
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (z < minZ) minZ = z;
    if (z > maxZ) maxZ = z;
  }

  const dx = Math.max(-minX, Math.min(state.width - 1 - maxX, rawDx));
  const dz = Math.max(-minZ, Math.min(state.height - 1 - maxZ, rawDz));
  return { dx, dz };
}

function commitMoveSelection(dx, dz, copyMode) {
  if (dx === 0 && dz === 0) return;
  pushHistory();

  const sourceKeys = [...state.selectedCoords];
  const movedClones = [];
  const destKeySet = new Set();

  for (const key of sourceKeys) {
    const srcCell = state.cells[key];
    if (!srcCell) continue;
    const nx = srcCell.coordinate[0] + dx;
    const nz = srcCell.coordinate[1] + dz;
    const destKey = coordKey(nx, nz);
    const cloned = cloneCell(srcCell);
    cloned.coordinate = [nx, nz];
    movedClones.push({ destKey, cloned });
    destKeySet.add(destKey);
  }

  // Reset vacated source cells to empty ROAD unless holding Alt (copyMode)
  if (!copyMode) {
    for (const key of sourceKeys) {
      if (!destKeySet.has(key)) {
        const { x, z } = parseKey(key);
        state.cells[key] = createDefaultCell(x, z, "ROAD");
      }
    }
  }

  // Overwrite destination cells with moved configurations
  const newSelected = [];
  for (const { destKey, cloned } of movedClones) {
    state.cells[destKey] = cloned;
    newSelected.push(destKey);
  }

  state.selectedCoords = newSelected;
  syncInspector();
  updateStats();
  saveToLocalStorage();
  setStatusMessage(
    `${copyMode ? "Copied" : "Moved"} ${newSelected.length} cell(s) by (${dx >= 0 ? "+" : ""}${dx}, ${dz >= 0 ? "+" : ""}${dz}).`
  );
}

// Pointer Events on Canvas
canvas.addEventListener("mousedown", (evt) => {
  if (evt.button !== 0) return;
  const hit = canvasEventToCell(evt);
  if (!hit) return;

  state.isPointerDown = true;
  state.dragStartCell = hit;
  state.dragCurrentCell = hit;
  state.isMovingSelection = false;
  state.moveCopyMode = Boolean(evt.altKey);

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
  } else if (state.tool === "move") {
    const key = coordKey(hit.x, hit.z);
    if (state.selectedCoords.includes(key)) {
      state.isMovingSelection = true;
    } else {
      state.selectedCoords = [key];
      syncInspector();
    }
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
    } else if (state.tool === "move" && state.isMovingSelection) {
      const { dx, dz } = getClampedMoveDelta();
      commitMoveSelection(dx, dz, state.moveCopyMode);
    } else if (state.tool === "select" || (state.tool === "move" && !state.isMovingSelection)) {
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
  state.isMovingSelection = false;
  state.moveCopyMode = false;
  saveToLocalStorage();
  render();
});

function applyDirectedFlowToCell(x, z, side) {
  const cell = state.cells[coordKey(x, z)];
  if (!cell) return;
  if (cell.cell_type === "ROAD" || cell.cell_type === "PAVEMENT") {
    const set = new Set(normalizeFlowArray(cell.flow));
    set.add(side);
    cell.flow = Array.from(set);
  } else if (cell.cell_type === "CROSSWALK" || cell.cell_type === "FOOTBRIDGE") {
    const existing = normalizeFlowArray(
      cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow
    );
    const set = new Set(existing);
    set.add(side);
    cell.pedestrian_flows = Array.from(set);
    delete cell.pedestrian_flow;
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
      } else if (state.brushType === "PAVEMENT") {
        if (state.brushPavementFlows.has(side)) state.brushPavementFlows.delete(side);
        else state.brushPavementFlows.add(side);
      } else if (state.brushType === "CROSSWALK") {
        if (state.brushCwPedFlows.has(side)) state.brushCwPedFlows.delete(side);
        else state.brushCwPedFlows.add(side);
      } else if (state.brushType === "FOOTBRIDGE") {
        if (state.brushFbPedFlows.has(side)) state.brushFbPedFlows.delete(side);
        else state.brushFbPedFlows.add(side);
      }
      syncBrushWidgets();
    });
  });

  document.querySelectorAll("#road-flow-shortcuts .btn-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sc = btn.dataset.shortcut;
      const makeSet = () => {
        if (sc === "v2") return new Set(["Z_POSITIVE", "Z_NEGATIVE"]);
        if (sc === "h2") return new Set(["X_NEGATIVE", "X_POSITIVE"]);
        if (sc === "all4") return new Set(SIDES);
        return new Set();
      };
      if (state.brushType === "ROAD") state.brushRoadFlows = makeSet();
      else if (state.brushType === "PAVEMENT") state.brushPavementFlows = makeSet();
      else if (state.brushType === "CROSSWALK") state.brushCwPedFlows = makeSet();
      else if (state.brushType === "FOOTBRIDGE") state.brushFbPedFlows = makeSet();
      syncBrushWidgets();
    });
  });

  document.querySelectorAll("#brush-veh-flow-compass .compass-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      const targetSet = state.brushType === "FOOTBRIDGE" ? state.brushFbVehFlows : state.brushCwVehFlows;
      if (targetSet.has(side)) targetSet.delete(side);
      else targetSet.add(side);
      syncBrushWidgets();
    });
  });

  document.getElementById("brush-pavement-fb-edge").addEventListener("change", (e) => {
    state.brushPavementFbEdge = e.target.checked;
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
  const pavementGroup = document.getElementById("brush-pavement-group");
  const parkGroup = document.getElementById("brush-park-group");
  const shortcuts = document.getElementById("road-flow-shortcuts");
  const flowLabel = document.getElementById("brush-flow-label");
  const vehFlowLabel = document.getElementById("brush-veh-flow-label");

  pavementGroup.classList.add("hidden");

  if (state.brushType === "ROAD") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.add("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.remove("hidden");
    flowLabel.textContent = "Road Vehicular Flow (Set[Side]):";
  } else if (state.brushType === "PAVEMENT") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.add("hidden");
    pavementGroup.classList.remove("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.remove("hidden");
    flowLabel.textContent = "Pavement Pedestrian Flows (Set[Side]):";
  } else if (state.brushType === "CROSSWALK") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.remove("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.remove("hidden");
    flowLabel.textContent = "Crosswalk Pedestrian Flows (Set[Side]):";
    vehFlowLabel.textContent = "Crosswalk Vehicular Flows (Set[Side]):";
  } else if (state.brushType === "FOOTBRIDGE") {
    primaryGroup.classList.remove("hidden");
    secondaryGroup.classList.remove("hidden");
    parkGroup.classList.add("hidden");
    shortcuts.classList.remove("hidden");
    flowLabel.textContent = "Footbridge Pedestrian Flows (Set[Side]):";
    vehFlowLabel.textContent = "Footbridge Vehicular Flows (Set[Side]):";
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
    let isActive = false;
    if (state.brushType === "ROAD") isActive = state.brushRoadFlows.has(side);
    else if (state.brushType === "PAVEMENT") isActive = state.brushPavementFlows.has(side);
    else if (state.brushType === "CROSSWALK") isActive = state.brushCwPedFlows.has(side);
    else if (state.brushType === "FOOTBRIDGE") isActive = state.brushFbPedFlows.has(side);
    btn.classList.toggle("active", isActive);
  });

  const activeVehSet = state.brushType === "FOOTBRIDGE" ? state.brushFbVehFlows : state.brushCwVehFlows;
  document.querySelectorAll("#brush-veh-flow-compass .compass-btn").forEach((btn) => {
    btn.classList.toggle("active", activeVehSet.has(btn.dataset.side));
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
        cell.flow = normalizeFlowArray(cell.flow);
        cell.vtl = cell.vtl || null;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PAVEMENT") {
        const existing = normalizeFlowArray(cell.flow);
        cell.flow = existing.length ? existing : ["Z_POSITIVE", "Z_NEGATIVE"];
        cell.has_footbridge_edge = Boolean(cell.has_footbridge_edge);
        cell.ptl = cell.ptl || null;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.vtl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "CROSSWALK") {
        const existingPed = normalizeFlowArray(
          cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow
        );
        cell.pedestrian_flows = existingPed.length ? existingPed : ["X_POSITIVE", "X_NEGATIVE"];
        cell.vehicular_flows = Array.isArray(cell.vehicular_flows)
          ? cell.vehicular_flows
          : cell.vehicular_flow
          ? [cell.vehicular_flow]
          : ["Z_NEGATIVE"];
        cell.vtl = cell.vtl || null;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.has_footbridge_edge;
        delete cell.flow;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "FOOTBRIDGE") {
        cell.pedestrian_flows = Array.isArray(cell.pedestrian_flows)
          ? cell.pedestrian_flows
          : ["X_POSITIVE", "X_NEGATIVE"];
        cell.vehicular_flows = Array.isArray(cell.vehicular_flows)
          ? cell.vehicular_flows
          : ["Z_POSITIVE", "Z_NEGATIVE"];
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.vehicular_flow;
        delete cell.has_footbridge_edge;
        delete cell.vtl;
        delete cell.ptl;
        delete cell.index;
        delete cell.capacity;
      } else if (newType === "PARK") {
        cell.index = cell.index || getNextFreeParkIndex();
        cell.capacity = cell.capacity || 5;
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
        delete cell.vtl;
        delete cell.ptl;
      } else {
        delete cell.flow;
        delete cell.pedestrian_flow;
        delete cell.pedestrian_flows;
        delete cell.vehicular_flow;
        delete cell.vehicular_flows;
        delete cell.has_footbridge_edge;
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
    const index = Math.max(0, parseInt(document.getElementById("insp-road-vtl-index").value, 10) || 0);
    const light = document.getElementById("insp-road-vtl-light").value;
    const direction = document.getElementById("insp-road-vtl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "ROAD") {
        cell.vtl = enabled ? { enabled: true, index, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-road-vtl-enabled").addEventListener("change", updateRoadVTLFromInspector);
  document.getElementById("insp-road-vtl-index").addEventListener("change", updateRoadVTLFromInspector);
  document.getElementById("insp-road-vtl-light").addEventListener("change", updateRoadVTLFromInspector);
  document.getElementById("insp-road-vtl-direction").addEventListener("change", updateRoadVTLFromInspector);

  // Pavement flows (Set[Side]), footbridge edge & PTL
  document.querySelectorAll("#insp-pavement-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-pavement-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "PAVEMENT") {
          cell.flow = [...checkedSides];
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

  document.getElementById("insp-pavement-fb-edge").addEventListener("change", (e) => {
    pushHistory();
    const val = e.target.checked;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PAVEMENT") {
        cell.has_footbridge_edge = val;
      }
    }
    syncInspector();
    saveToLocalStorage();
    render();
  });

  const updatePTLFromInspector = () => {
    pushHistory();
    const enabled = document.getElementById("insp-ptl-enabled").checked;
    const index = Math.max(0, parseInt(document.getElementById("insp-ptl-index").value, 10) || 0);
    const light = document.getElementById("insp-ptl-light").value;
    const direction = document.getElementById("insp-ptl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "PAVEMENT") {
        cell.ptl = enabled ? { enabled: true, index, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-ptl-enabled").addEventListener("change", updatePTLFromInspector);
  document.getElementById("insp-ptl-index").addEventListener("change", updatePTLFromInspector);
  document.getElementById("insp-ptl-light").addEventListener("change", updatePTLFromInspector);
  document.getElementById("insp-ptl-direction").addEventListener("change", updatePTLFromInspector);

  // Crosswalk flows & VTL
  document.querySelectorAll("#insp-cw-ped-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-cw-ped-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "CROSSWALK") {
          cell.pedestrian_flows = [...checkedSides];
          delete cell.pedestrian_flow;
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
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
    const index = Math.max(0, parseInt(document.getElementById("insp-vtl-index").value, 10) || 0);
    const light = document.getElementById("insp-vtl-light").value;
    const direction = document.getElementById("insp-vtl-direction").value;
    for (const key of state.selectedCoords) {
      const cell = state.cells[key];
      if (cell && cell.cell_type === "CROSSWALK") {
        cell.vtl = enabled ? { enabled: true, index, light, direction } : null;
      }
    }
    syncInspector();
    updateStats();
    saveToLocalStorage();
    render();
  };
  document.getElementById("insp-vtl-enabled").addEventListener("change", updateVTLFromInspector);
  document.getElementById("insp-vtl-index").addEventListener("change", updateVTLFromInspector);
  document.getElementById("insp-vtl-light").addEventListener("change", updateVTLFromInspector);
  document.getElementById("insp-vtl-direction").addEventListener("change", updateVTLFromInspector);

  // Footbridge pedestrian & vehicular flows
  document.querySelectorAll("#insp-fb-ped-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-fb-ped-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "FOOTBRIDGE") {
          cell.pedestrian_flows = [...checkedSides];
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

  document.querySelectorAll("#insp-fb-veh-flows input[type='checkbox']").forEach((chk) => {
    chk.addEventListener("change", () => {
      pushHistory();
      const checkedSides = Array.from(
        document.querySelectorAll("#insp-fb-veh-flows input[type='checkbox']:checked")
      ).map((el) => el.value);
      for (const key of state.selectedCoords) {
        const cell = state.cells[key];
        if (cell && cell.cell_type === "FOOTBRIDGE") {
          cell.vehicular_flows = [...checkedSides];
        }
      }
      syncInspector();
      saveToLocalStorage();
      render();
    });
  });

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
  document.getElementById("insp-section-footbridge").classList.toggle("hidden", cell.cell_type !== "FOOTBRIDGE");
  document.getElementById("insp-section-park").classList.toggle("hidden", cell.cell_type !== "PARK");

  if (cell.cell_type === "ROAD") {
    const fSet = new Set(normalizeFlowArray(cell.flow));
    document.querySelectorAll("#insp-road-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = fSet.has(chk.value);
    });
    const hasRoadVTL = Boolean(cell.vtl && cell.vtl.enabled !== false);
    document.getElementById("insp-road-vtl-enabled").checked = hasRoadVTL;
    document.getElementById("insp-road-vtl-fields").classList.toggle("hidden", !hasRoadVTL);
    if (hasRoadVTL) {
      document.getElementById("insp-road-vtl-index").value = Number(cell.vtl.index ?? 1);
      document.getElementById("insp-road-vtl-light").value = cell.vtl.light || "GREEN";
      document.getElementById("insp-road-vtl-direction").value = cell.vtl.direction || "Z_POSITIVE";
    }
  } else if (cell.cell_type === "PAVEMENT") {
    const pfSet = new Set(normalizeFlowArray(cell.flow));
    document.querySelectorAll("#insp-pavement-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = pfSet.has(chk.value);
    });
    document.getElementById("insp-pavement-fb-edge").checked = Boolean(cell.has_footbridge_edge);
    const hasPTL = Boolean(cell.ptl && cell.ptl.enabled !== false);
    document.getElementById("insp-ptl-enabled").checked = hasPTL;
    document.getElementById("insp-ptl-fields").classList.toggle("hidden", !hasPTL);
    if (hasPTL) {
      document.getElementById("insp-ptl-index").value = Number(cell.ptl.index ?? 1);
      document.getElementById("insp-ptl-light").value = cell.ptl.light || "GREEN";
      document.getElementById("insp-ptl-direction").value = cell.ptl.direction || "X_POSITIVE";
    }
  } else if (cell.cell_type === "CROSSWALK") {
    const pFlows = normalizeFlowArray(
      cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow
    );
    const pfSet = new Set(pFlows);
    document.querySelectorAll("#insp-cw-ped-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = pfSet.has(chk.value);
    });
    const vFlows = normalizeFlowArray(
      cell.vehicular_flows !== undefined ? cell.vehicular_flows : cell.vehicular_flow
    );
    const vfSet = new Set(vFlows);
    document.querySelectorAll("#insp-cw-veh-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = vfSet.has(chk.value);
    });
    const hasVTL = Boolean(cell.vtl && cell.vtl.enabled !== false);
    document.getElementById("insp-vtl-enabled").checked = hasVTL;
    document.getElementById("insp-vtl-fields").classList.toggle("hidden", !hasVTL);
    if (hasVTL) {
      document.getElementById("insp-vtl-index").value = Number(cell.vtl.index ?? 1);
      document.getElementById("insp-vtl-light").value = cell.vtl.light || "GREEN";
      document.getElementById("insp-vtl-direction").value = cell.vtl.direction || "Z_POSITIVE";
    }
  } else if (cell.cell_type === "FOOTBRIDGE") {
    const pedSet = new Set(normalizeFlowArray(cell.pedestrian_flows));
    document.querySelectorAll("#insp-fb-ped-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = pedSet.has(chk.value);
    });
    const vehSet = new Set(normalizeFlowArray(cell.vehicular_flows));
    document.querySelectorAll("#insp-fb-veh-flows input[type='checkbox']").forEach((chk) => {
      chk.checked = vehSet.has(chk.value);
    });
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

// Traffic Light Coordination Groups Manager
function initTLGroupsPanel() {
  document.querySelectorAll("#tl-group-tabs .tl-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.tlGroupTab = tab.dataset.tab;
      state.highlightedGroup = null;
      document.querySelectorAll("#tl-group-tabs .tl-tab").forEach((t) => {
        t.classList.toggle("active", t.dataset.tab === state.tlGroupTab);
      });
      renderTLGroups();
      render();
    });
  });

  document.getElementById("btn-add-tl-group").addEventListener("click", () => {
    pushHistory();
    if (state.tlGroupTab === "vtl") {
      state.vtlGroups.push([]);
    } else {
      state.vtlPtlGroups.push({ vtl_indices: [], ptl_indices: [] });
    }
    renderTLGroups();
    saveToLocalStorage();
  });
}

function renderTLGroups() {
  const container = document.getElementById("tl-groups-list");
  if (!container) return;
  container.innerHTML = "";

  if (state.tlGroupTab === "vtl") {
    if (state.vtlGroups.length === 0) {
      container.innerHTML = `<p class="panel-hint">No VTL-Groups defined. Click "+ New Group" to coordinate VTL indices.</p>`;
      return;
    }
    state.vtlGroups.forEach((group, gIdx) => {
      const card = document.createElement("div");
      const isHL = state.highlightedGroup && state.highlightedGroup.type === "vtl" && state.highlightedGroup.index === gIdx;
      card.className = `tl-group-card${isHL ? " highlighted" : ""}`;

      card.addEventListener("mouseenter", () => {
        state.highlightedGroup = { type: "vtl", index: gIdx };
        render();
      });
      card.addEventListener("mouseleave", () => {
        if (state.highlightedGroup && state.highlightedGroup.type === "vtl" && state.highlightedGroup.index === gIdx) {
          state.highlightedGroup = null;
          render();
        }
      });

      const head = document.createElement("div");
      head.className = "tl-group-card-head";
      head.innerHTML = `<strong>VTL-Group #${gIdx + 1}</strong>`;
      const delBtn = document.createElement("button");
      delBtn.className = "btn-link";
      delBtn.style.color = "#f7768e";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => {
        pushHistory();
        state.vtlGroups.splice(gIdx, 1);
        state.highlightedGroup = null;
        renderTLGroups();
        saveToLocalStorage();
        render();
      });
      head.appendChild(delBtn);
      card.appendChild(head);

      const chips = document.createElement("div");
      chips.className = "tl-chips";
      group.forEach((vIdx) => {
        const chip = document.createElement("span");
        chip.className = "index-chip";
        chip.textContent = `V${vIdx}`;
        const rm = document.createElement("button");
        rm.textContent = "×";
        rm.addEventListener("click", () => {
          pushHistory();
          state.vtlGroups[gIdx] = state.vtlGroups[gIdx].filter((x) => x !== vIdx);
          renderTLGroups();
          saveToLocalStorage();
          render();
        });
        chip.appendChild(rm);
        chips.appendChild(chip);
      });
      card.appendChild(chips);

      const row = document.createElement("div");
      row.className = "tl-group-add-row";
      const inp = document.createElement("input");
      inp.type = "number";
      inp.min = "0";
      inp.placeholder = "VTL #";
      const addBtn = document.createElement("button");
      addBtn.className = "btn-chip";
      addBtn.textContent = "+ Add";
      addBtn.addEventListener("click", () => {
        const val = parseInt(inp.value, 10);
        if (Number.isNaN(val)) return;
        pushHistory();
        const s = new Set(state.vtlGroups[gIdx]);
        s.add(val);
        state.vtlGroups[gIdx] = Array.from(s).sort((a, b) => a - b);
        renderTLGroups();
        saveToLocalStorage();
        render();
      });
      const selBtn = document.createElement("button");
      selBtn.className = "btn-chip";
      selBtn.textContent = "+ From Selected";
      selBtn.title = "Add VTL indices from currently selected cells";
      selBtn.addEventListener("click", () => {
        const s = new Set(state.vtlGroups[gIdx]);
        let added = 0;
        for (const key of state.selectedCoords) {
          const c = state.cells[key];
          if (c && (c.cell_type === "ROAD" || c.cell_type === "CROSSWALK") && c.vtl && c.vtl.enabled !== false) {
            s.add(Number(c.vtl.index ?? 0));
            added++;
          }
        }
        if (added > 0) {
          pushHistory();
          state.vtlGroups[gIdx] = Array.from(s).sort((a, b) => a - b);
          renderTLGroups();
          saveToLocalStorage();
          render();
        } else {
          setStatusMessage("No enabled VTL found in selected cells.");
        }
      });
      row.appendChild(inp);
      row.appendChild(addBtn);
      row.appendChild(selBtn);
      card.appendChild(row);
      container.appendChild(card);
    });
  } else {
    if (state.vtlPtlGroups.length === 0) {
      container.innerHTML = `<p class="panel-hint">No VTL-PTL-Groups defined. Click "+ New Group" to pair VTL and PTL indices.</p>`;
      return;
    }
    state.vtlPtlGroups.forEach((group, gIdx) => {
      const card = document.createElement("div");
      const isHL = state.highlightedGroup && state.highlightedGroup.type === "vtl_ptl" && state.highlightedGroup.index === gIdx;
      card.className = `tl-group-card${isHL ? " highlighted" : ""}`;

      card.addEventListener("mouseenter", () => {
        state.highlightedGroup = { type: "vtl_ptl", index: gIdx };
        render();
      });
      card.addEventListener("mouseleave", () => {
        if (state.highlightedGroup && state.highlightedGroup.type === "vtl_ptl" && state.highlightedGroup.index === gIdx) {
          state.highlightedGroup = null;
          render();
        }
      });

      const head = document.createElement("div");
      head.className = "tl-group-card-head";
      head.innerHTML = `<strong>VTL-PTL-Group #${gIdx + 1}</strong>`;
      const delBtn = document.createElement("button");
      delBtn.className = "btn-link";
      delBtn.style.color = "#f7768e";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => {
        pushHistory();
        state.vtlPtlGroups.splice(gIdx, 1);
        state.highlightedGroup = null;
        renderTLGroups();
        saveToLocalStorage();
        render();
      });
      head.appendChild(delBtn);
      card.appendChild(head);

      const chips = document.createElement("div");
      chips.className = "tl-chips";
      (group.vtl_indices || []).forEach((vIdx) => {
        const chip = document.createElement("span");
        chip.className = "index-chip";
        chip.textContent = `V${vIdx}`;
        const rm = document.createElement("button");
        rm.textContent = "×";
        rm.addEventListener("click", () => {
          pushHistory();
          group.vtl_indices = group.vtl_indices.filter((x) => x !== vIdx);
          renderTLGroups();
          saveToLocalStorage();
          render();
        });
        chip.appendChild(rm);
        chips.appendChild(chip);
      });
      (group.ptl_indices || []).forEach((pIdx) => {
        const chip = document.createElement("span");
        chip.className = "index-chip ptl";
        chip.textContent = `P${pIdx}`;
        const rm = document.createElement("button");
        rm.textContent = "×";
        rm.addEventListener("click", () => {
          pushHistory();
          group.ptl_indices = group.ptl_indices.filter((x) => x !== pIdx);
          renderTLGroups();
          saveToLocalStorage();
          render();
        });
        chip.appendChild(rm);
        chips.appendChild(chip);
      });
      card.appendChild(chips);

      const row = document.createElement("div");
      row.className = "tl-group-add-row";
      const inp = document.createElement("input");
      inp.type = "number";
      inp.min = "0";
      inp.placeholder = "Idx #";
      const addVBtn = document.createElement("button");
      addVBtn.className = "btn-chip";
      addVBtn.textContent = "+ VTL";
      addVBtn.addEventListener("click", () => {
        const val = parseInt(inp.value, 10);
        if (Number.isNaN(val)) return;
        pushHistory();
        const s = new Set(group.vtl_indices || []);
        s.add(val);
        group.vtl_indices = Array.from(s).sort((a, b) => a - b);
        renderTLGroups();
        saveToLocalStorage();
        render();
      });
      const addPBtn = document.createElement("button");
      addPBtn.className = "btn-chip";
      addPBtn.textContent = "+ PTL";
      addPBtn.addEventListener("click", () => {
        const val = parseInt(inp.value, 10);
        if (Number.isNaN(val)) return;
        pushHistory();
        const s = new Set(group.ptl_indices || []);
        s.add(val);
        group.ptl_indices = Array.from(s).sort((a, b) => a - b);
        renderTLGroups();
        saveToLocalStorage();
        render();
      });
      const selBtn = document.createElement("button");
      selBtn.className = "btn-chip";
      selBtn.textContent = "+ Sel";
      selBtn.title = "Add VTL & PTL indices from currently selected cells";
      selBtn.addEventListener("click", () => {
        const vs = new Set(group.vtl_indices || []);
        const ps = new Set(group.ptl_indices || []);
        let added = 0;
        for (const key of state.selectedCoords) {
          const c = state.cells[key];
          if (!c) continue;
          if ((c.cell_type === "ROAD" || c.cell_type === "CROSSWALK") && c.vtl && c.vtl.enabled !== false) {
            vs.add(Number(c.vtl.index ?? 0));
            added++;
          }
          if (c.cell_type === "PAVEMENT" && c.ptl && c.ptl.enabled !== false) {
            ps.add(Number(c.ptl.index ?? 0));
            added++;
          }
        }
        if (added > 0) {
          pushHistory();
          group.vtl_indices = Array.from(vs).sort((a, b) => a - b);
          group.ptl_indices = Array.from(ps).sort((a, b) => a - b);
          renderTLGroups();
          saveToLocalStorage();
          render();
        } else {
          setStatusMessage("No enabled VTL or PTL found in selected cells.");
        }
      });
      row.appendChild(inp);
      row.appendChild(addVBtn);
      row.appendChild(addPBtn);
      row.appendChild(selBtn);
      card.appendChild(row);
      container.appendChild(card);
    });
  }
}

// Statistics & Validation
function updateStats() {
  const counts = {
    ROAD: 0,
    PAVEMENT: 0,
    CROSSWALK: 0,
    FOOTBRIDGE: 0,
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
    out.flow = Array.from(new Set(normalizeFlowArray(cell.flow)));
    out.vtl =
      cell.vtl && cell.vtl.enabled !== false
        ? {
            enabled: true,
            index: Number(cell.vtl.index ?? 0),
            direction: cell.vtl.direction || "Z_POSITIVE",
            light: cell.vtl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "PAVEMENT") {
    out.flow = Array.from(new Set(normalizeFlowArray(cell.flow)));
    out.has_footbridge_edge = Boolean(cell.has_footbridge_edge);
    out.ptl =
      cell.ptl && cell.ptl.enabled !== false
        ? {
            enabled: true,
            index: Number(cell.ptl.index ?? 0),
            direction: cell.ptl.direction || "X_POSITIVE",
            light: cell.ptl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "CROSSWALK") {
    const pFlows = normalizeFlowArray(
      cell.pedestrian_flows !== undefined ? cell.pedestrian_flows : cell.pedestrian_flow
    );
    out.pedestrian_flows = Array.from(new Set(pFlows));
    const vFlows = normalizeFlowArray(
      cell.vehicular_flows !== undefined ? cell.vehicular_flows : cell.vehicular_flow
    );
    out.vehicular_flows = Array.from(new Set(vFlows));
    out.vtl =
      cell.vtl && cell.vtl.enabled !== false
        ? {
            enabled: true,
            index: Number(cell.vtl.index ?? 0),
            direction: cell.vtl.direction || "Z_POSITIVE",
            light: cell.vtl.light || "GREEN",
          }
        : null;
  } else if (cell.cell_type === "FOOTBRIDGE") {
    out.pedestrian_flows = Array.from(new Set(normalizeFlowArray(cell.pedestrian_flows)));
    out.vehicular_flows = Array.from(new Set(normalizeFlowArray(cell.vehicular_flows)));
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
    version: "1.1",
    width: state.width,
    height: state.height,
    torus: state.torus,
    traffic_light_groups: {
      vtl_groups: state.vtlGroups
        .map((g) => Array.from(new Set(g.map(Number))).sort((a, b) => a - b))
        .filter((g) => g.length > 0),
      vtl_ptl_groups: state.vtlPtlGroups
        .map((g) => ({
          vtl_indices: Array.from(new Set((g.vtl_indices || []).map(Number))).sort((a, b) => a - b),
          ptl_indices: Array.from(new Set((g.ptl_indices || []).map(Number))).sort((a, b) => a - b),
        }))
        .filter((g) => g.vtl_indices.length > 0 || g.ptl_indices.length > 0),
    },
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

  // Import Traffic Light Groups
  const rawGroups = data.traffic_light_groups || {};
  state.vtlGroups = Array.isArray(rawGroups.vtl_groups)
    ? rawGroups.vtl_groups
        .map((g) => (Array.isArray(g) ? g : Array.isArray(g.indices) ? g.indices : []).map(Number))
        .filter((g) => g.length > 0)
    : [];
  state.vtlPtlGroups = Array.isArray(rawGroups.vtl_ptl_groups)
    ? rawGroups.vtl_ptl_groups
        .filter((g) => g && typeof g === "object")
        .map((g) => ({
          vtl_indices: Array.isArray(g.vtl_indices) ? g.vtl_indices.map(Number) : [],
          ptl_indices: Array.isArray(g.ptl_indices) ? g.ptl_indices.map(Number) : [],
        }))
    : [];

  if (Array.isArray(data.cells)) {
    for (const raw of data.cells) {
      if (!Array.isArray(raw.coordinate) || raw.coordinate.length < 2) continue;
      const x = parseInt(raw.coordinate[0], 10);
      const z = parseInt(raw.coordinate[1], 10);
      if (x < 0 || x >= width || z < 0 || z >= height) continue;

      const cell = createDefaultCell(x, z, raw.cell_type || "ROAD");
      cell.borders = Array.isArray(raw.borders) ? raw.borders : [];
      if (cell.cell_type === "ROAD") {
        cell.flow = normalizeFlowArray(raw.flow);
        cell.vtl =
          raw.vtl && raw.vtl.enabled !== false
            ? {
                enabled: true,
                index: Number(raw.vtl.index ?? 0),
                direction: raw.vtl.direction || "Z_POSITIVE",
                light: raw.vtl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "PAVEMENT") {
        cell.flow = normalizeFlowArray(raw.flow !== undefined ? raw.flow : raw.flows);
        cell.has_footbridge_edge = Boolean(raw.has_footbridge_edge);
        cell.ptl =
          raw.ptl && raw.ptl.enabled !== false
            ? {
                enabled: true,
                index: Number(raw.ptl.index ?? 0),
                direction: raw.ptl.direction || "X_POSITIVE",
                light: raw.ptl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "CROSSWALK") {
        const rawPF = raw.pedestrian_flows !== undefined ? raw.pedestrian_flows : raw.pedestrian_flow;
        cell.pedestrian_flows = normalizeFlowArray(rawPF);
        const rawVF = raw.vehicular_flows !== undefined ? raw.vehicular_flows : raw.vehicular_flow;
        cell.vehicular_flows = normalizeFlowArray(rawVF);
        cell.vtl =
          raw.vtl && raw.vtl.enabled !== false
            ? {
                enabled: true,
                index: Number(raw.vtl.index ?? 0),
                direction: raw.vtl.direction || "Z_POSITIVE",
                light: raw.vtl.light || "GREEN",
              }
            : null;
      } else if (cell.cell_type === "FOOTBRIDGE") {
        cell.pedestrian_flows = normalizeFlowArray(raw.pedestrian_flows);
        cell.vehicular_flows = normalizeFlowArray(raw.vehicular_flows);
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
  renderTLGroups();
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
  else if (key === "m") setTool("move");
  else if (key === "1") setBrushType("ROAD");
  else if (key === "2") setBrushType("PAVEMENT");
  else if (key === "3") setBrushType("CROSSWALK");
  else if (key === "4") setBrushType("PARK");
  else if (key === "5") setBrushType("BUILDING");
  else if (key === "6") setBrushType("MEDIAN_STRIP");
  else if (key === "7") setBrushType("FOOTBRIDGE");
});

// Bootstrap Application
function bootstrap() {
  initLeftSidebar();
  initRightInspector();
  initTLGroupsPanel();
  initTopToolbar();
  loadReferenceImage();

  const restored = loadFromLocalStorage();
  if (!restored) {
    initGrid(38, 54, false);
  }
  syncBrushWidgets();
  resizeCanvas();
  syncInspector();
  renderTLGroups();
  updateStats();
}

bootstrap();
