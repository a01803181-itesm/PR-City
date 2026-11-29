using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.ProBuilder;

namespace PRCity.EditorTools
{
    public readonly struct CellMaterialAssignment
    {
        public readonly PRCityMaterialId TopMaterialId;
        public readonly PRCityMaterialId SideMaterialId;
        public readonly int RotationStepsCW; // 0, 1 (90° CW), 2 (180°), 3 (270° CW)
        public readonly bool FlipU;

        public CellMaterialAssignment(PRCityMaterialId topId, PRCityMaterialId sideId, int rotationStepsCW = 0, bool flipU = false)
        {
            TopMaterialId = topId;
            SideMaterialId = sideId;
            RotationStepsCW = ((rotationStepsCW % 4) + 4) % 4;
            FlipU = flipU;
        }
    }

    public static class PRCityMaterialAutoAssigner
    {
        private const string JsonRelativePath = "StreamingAssets/city.json";
        private const float CellSize = 4.0f;

        // 4-bit direction bitmask matching canonical orientation:
        // Bit 0: West (X_NEGATIVE, u=0), Bit 1: South (Z_NEGATIVE, v=0), Bit 2: East (X_POSITIVE, u=1), Bit 3: North (Z_POSITIVE, v=1)
        private const int DirW = 1 << 0;
        private const int DirS = 1 << 1;
        private const int DirE = 1 << 2;
        private const int DirN = 1 << 3;

#pragma warning disable 0649
        [Serializable]
        private class CityMapDTO
        {
            public int width;
            public int height;
            public List<CityCellDTO> cells;
        }

        [Serializable]
        private class CityCellDTO
        {
            public int[] coordinate;
            public string cell_type;
            public string[] borders;
            public string[] flow;
            public string[] pedestrian_flows;
            public string[] vehicular_flows;
            public int index;
        }
#pragma warning restore 0649

        public static bool TryApplyToCityRoot(GameObject cityRoot, PRCityMaterialSettings settings = null)
        {
            if (cityRoot == null)
            {
                Debug.LogWarning("[PR-City] Cannot auto-apply materials: cityRoot is null.");
                return false;
            }

            if (!PRCityMaterialCatalog.AreCustomMaterialsGenerated())
            {
                Debug.LogWarning("[PR-City] Custom materials have not been generated yet. Run 'PR-City/Material Generator Window' first.");
                return false;
            }

            string fullJsonPath = Path.Combine(Application.dataPath, JsonRelativePath);
            if (!File.Exists(fullJsonPath))
            {
                Debug.LogError($"[PR-City] Could not find city.json at: {fullJsonPath}");
                return false;
            }

            CityMapDTO mapData = JsonUtility.FromJson<CityMapDTO>(File.ReadAllText(fullJsonPath));
            if (mapData == null || mapData.cells == null)
            {
                Debug.LogError("[PR-City] Failed to parse city.json.");
                return false;
            }

            if (settings == null)
                settings = PRCityMaterialSettings.Load();

            // Build lookup grid
            var grid = new Dictionary<Vector2Int, CityCellDTO>(mapData.cells.Count);
            foreach (var cell in mapData.cells)
            {
                if (cell.coordinate != null && cell.coordinate.Length >= 2)
                    grid[new Vector2Int(cell.coordinate[0], cell.coordinate[1])] = cell;
            }

            // Preload all generated materials
            var matCache = new Dictionary<PRCityMaterialId, Material>();
            foreach (var desc in PRCityMaterialCatalog.All)
            {
                Material m = PRCityMaterialCatalog.LoadMaterial(desc.Id);
                if (m != null)
                    matCache[desc.Id] = m;
            }

            ProBuilderMesh[] meshes = cityRoot.GetComponentsInChildren<ProBuilderMesh>(true);
            int appliedCount = 0;

            try
            {
                for (int i = 0; i < meshes.Length; i++)
                {
                    if (i % 100 == 0)
                    {
                        EditorUtility.DisplayProgressBar(
                            "Applying PR-City Custom Materials",
                            $"Processing block {i + 1} / {meshes.Length}...",
                            (float)i / Mathf.Max(1, meshes.Length)
                        );
                    }

                    ProBuilderMesh pbMesh = meshes[i];
                    if (pbMesh == null)
                        continue;

                    if (!TryResolveGridCoord(pbMesh, out Vector2Int coord))
                        continue;

                    if (!grid.TryGetValue(coord, out CityCellDTO cell))
                        continue;

                    if (!TryClassifyCell(cell, grid, settings, out CellMaterialAssignment assignment))
                        continue;

                    if (!matCache.TryGetValue(assignment.TopMaterialId, out Material topMat))
                        continue;
                    if (!matCache.TryGetValue(assignment.SideMaterialId, out Material sideMat))
                        sideMat = topMat;

                    Undo.RecordObject(pbMesh, "Apply PR-City Custom Materials");
                    ApplyMaterialsAndTopUV(pbMesh, topMat, sideMat, assignment.RotationStepsCW, assignment.FlipU);
                    appliedCount++;
                }

                Debug.Log($"[PR-City] Auto-applied custom top-face materials & UVs to {appliedCount} ProBuilder blocks.");
                return appliedCount > 0;
            }
            finally
            {
                EditorUtility.ClearProgressBar();
            }
        }

        public static void ApplyToSceneSkeleton(PRCityMaterialSettings settings = null)
        {
            GameObject root = GameObject.Find("PRCity_Skeleton");
            if (root == null)
            {
                EditorUtility.DisplayDialog(
                    "PRCity_Skeleton Not Found",
                    "Could not find a GameObject named 'PRCity_Skeleton' in the active scene.\n\nGenerate the city skeleton first via 'PR-City/Generate ProBuilder City Skeleton'.",
                    "OK"
                );
                return;
            }

            TryApplyToCityRoot(root, settings);
        }

        public static void RotateSelectedTopUVs(int deltaStepsCW)
        {
            GameObject[] selected = Selection.gameObjects;
            int count = 0;
            foreach (GameObject go in selected)
            {
                ProBuilderMesh pbMesh = go.GetComponent<ProBuilderMesh>();
                if (pbMesh == null)
                    continue;

                Undo.RecordObject(pbMesh, "Rotate Block Top UV");
                TransformTopFaceUVsInPlace(pbMesh, deltaStepsCW, flipHorizontal: false);
                count++;
            }

            if (count > 0)
                Debug.Log($"[PR-City] Rotated top-face UVs on {count} selected ProBuilder block(s).");
        }

        public static void FlipSelectedTopUVs()
        {
            GameObject[] selected = Selection.gameObjects;
            int count = 0;
            foreach (GameObject go in selected)
            {
                ProBuilderMesh pbMesh = go.GetComponent<ProBuilderMesh>();
                if (pbMesh == null)
                    continue;

                Undo.RecordObject(pbMesh, "Flip Block Top UV");
                TransformTopFaceUVsInPlace(pbMesh, deltaStepsCW: 0, flipHorizontal: true);
                count++;
            }

            if (count > 0)
                Debug.Log($"[PR-City] Flipped top-face UVs horizontally on {count} selected ProBuilder block(s).");
        }

        private static bool TryClassifyCell(
            CityCellDTO cell,
            Dictionary<Vector2Int, CityCellDTO> grid,
            PRCityMaterialSettings settings,
            out CellMaterialAssignment assignment)
        {
            string type = cell.cell_type ?? "";
            switch (type)
            {
                case "PAVEMENT":
                    assignment = ClassifyPavement(cell);
                    return true;

                case "CROSSWALK":
                    assignment = ClassifyCrosswalk(cell);
                    return true;

                case "ROAD":
                case "FOOTBRIDGE":
                    assignment = ClassifyRoad(cell, grid, settings);
                    return true;

                default:
                    assignment = default;
                    return false;
            }
        }

        private static CellMaterialAssignment ClassifyPavement(CityCellDTO cell)
        {
            int mask = ParseDirectionMask(cell.borders);
            MapBorderMaskToCanonical(
                mask,
                PRCityMaterialId.Pavement_Raw,
                PRCityMaterialId.Pavement_Border_1Edge,
                PRCityMaterialId.Pavement_Border_2Parallel,
                PRCityMaterialId.Pavement_Border_2Corner,
                PRCityMaterialId.Pavement_Border_3Edge,
                PRCityMaterialId.Pavement_Border_4Edge,
                out PRCityMaterialId matId,
                out int rot
            );
            return new CellMaterialAssignment(matId, PRCityMaterialId.Pavement_Raw, rot, flipU: false);
        }

        private static CellMaterialAssignment ClassifyCrosswalk(CityCellDTO cell)
        {
            // Canonical Crosswalk_AbbeyRoad has stripes elongated along X (cars E-W) and stacked along Z (pedestrians N-S).
            int pedMask = ParseDirectionMask(cell.pedestrian_flows);
            bool pedRunsEW = (pedMask & (DirW | DirE)) != 0 && (pedMask & (DirN | DirS)) == 0;
            bool pedRunsNS = (pedMask & (DirN | DirS)) != 0 && (pedMask & (DirW | DirE)) == 0;

            if (pedRunsEW)
                return new CellMaterialAssignment(PRCityMaterialId.Crosswalk_AbbeyRoad, PRCityMaterialId.Road_Raw, rotationStepsCW: 1);
            if (pedRunsNS)
                return new CellMaterialAssignment(PRCityMaterialId.Crosswalk_AbbeyRoad, PRCityMaterialId.Road_Raw, rotationStepsCW: 0);

            // Fallback to borders when pedestrian_flows is mixed
            int borderMask = ParseDirectionMask(cell.borders);
            bool borderedNS = (borderMask & (DirN | DirS)) != 0 && (borderMask & (DirW | DirE)) == 0;
            return new CellMaterialAssignment(PRCityMaterialId.Crosswalk_AbbeyRoad, PRCityMaterialId.Road_Raw, rotationStepsCW: borderedNS ? 0 : 1);
        }

        private static CellMaterialAssignment ClassifyRoad(
            CityCellDTO cell,
            Dictionary<Vector2Int, CityCellDTO> grid,
            PRCityMaterialSettings settings)
        {
            Vector2Int coord = new Vector2Int(cell.coordinate[0], cell.coordinate[1]);
            int borderMask = ParseDirectionMask(cell.borders);
            int flowMask = GetVehicularFlowMask(cell);
            int borderCount = CountBits(borderMask);

            // 1. Stop Bar check immediately upstream of a CROSSWALK along vehicular flow
            if (settings.enableStopBarsBeforeCrosswalks && TryClassifyStopBar(coord, borderMask, flowMask, grid, out CellMaterialAssignment stopBar))
                return stopBar;

            // 2. 1-Cell Alley (2 parallel opposite borders: W+E or N+S)
            if (borderMask == (DirW | DirE) || borderMask == (DirN | DirS))
            {
                int rot = (borderMask == (DirW | DirE)) ? 0 : 1;
                PRCityMaterialId alleyMat = ResolveAlleyMaterial(settings.alleyMarkingMode);
                return new CellMaterialAssignment(alleyMat, PRCityMaterialId.Road_Raw, rot);
            }

            // 3. 90° Corner / Turn (2 adjacent borders)
            if (borderCount == 2)
            {
                MapBorderMaskToCanonical(
                    borderMask,
                    PRCityMaterialId.Road_Raw,
                    PRCityMaterialId.Road_Border_1Edge,
                    PRCityMaterialId.Road_Border_2Parallel,
                    PRCityMaterialId.Road_Border_2Corner,
                    PRCityMaterialId.Road_Border_3Edge,
                    PRCityMaterialId.Road_Border_4Edge,
                    out _,
                    out int rot
                );

                if (!settings.enableTurnMarkings)
                    return new CellMaterialAssignment(PRCityMaterialId.Road_Border_2Corner, PRCityMaterialId.Road_Raw, rot);

                PRCityMaterialId turnMat = settings.defaultStreetLaneStyle switch
                {
                    LaneDashStyle.Long => PRCityMaterialId.Road_WhiteLane_Turn_Long,
                    LaneDashStyle.Solid => PRCityMaterialId.Road_WhiteLane_Turn_Solid,
                    _ => PRCityMaterialId.Road_WhiteLane_Turn_Short
                };
                return new CellMaterialAssignment(turnMat, PRCityMaterialId.Road_Raw, rot);
            }

            // 4. 3-Edge (Dead-End) or 4-Edge (Isolated)
            if (borderCount >= 3)
            {
                MapBorderMaskToCanonical(
                    borderMask,
                    PRCityMaterialId.Road_Raw,
                    PRCityMaterialId.Road_Border_1Edge,
                    PRCityMaterialId.Road_Border_2Parallel,
                    PRCityMaterialId.Road_Border_2Corner,
                    PRCityMaterialId.Road_Border_3Edge,
                    PRCityMaterialId.Road_Border_4Edge,
                    out PRCityMaterialId matId,
                    out int rot
                );
                return new CellMaterialAssignment(matId, PRCityMaterialId.Road_Raw, rot);
            }

            // 5. 1-Edge Border (Straight outer lane of 2-cell street, 3-cell avenue, or 4-cell highway)
            if (borderCount == 1)
            {
                int rot = SingleEdgeRotation(borderMask);
                int oppDir = OppositeDir(borderMask);
                CityCellDTO oppCell = GetNeighbor(coord, oppDir, grid);

                if (!IsRoadLike(oppCell))
                    return new CellMaterialAssignment(PRCityMaterialId.Road_Border_1Edge, PRCityMaterialId.Road_Raw, rot);

                int oppBorderMask = ParseDirectionMask(oppCell.borders);
                int oppFlowMask = GetVehicularFlowMask(oppCell);

                // Opposing two-way 2-lane arterial? -> Yellow highway bordered seam
                if (AreOpposingParallelLanes(flowMask, oppFlowMask, oppDir))
                {
                    return new CellMaterialAssignment(PRCityMaterialId.Road_Highway_Bordered_Solid, PRCityMaterialId.Road_Raw, rot);
                }

                // Parallel same-direction lane?
                if (AreSameDirectionParallelLanes(flowMask, oppFlowMask, oppDir))
                {
                    // Multi-lane avenue/highway if neighbor has no borders
                    bool isWideAvenue = oppBorderMask == 0;
                    LaneDashStyle style = isWideAvenue ? settings.highwaySameDirStyle : settings.defaultStreetLaneStyle;

                    // If opposite interior cell sits in a cross-junction, use intersection continuity dashes
                    if (isWideAvenue && IsCrossJunctionNeighbor(coord, oppDir, borderMask, grid))
                        return new CellMaterialAssignment(ResolveWhiteIntersectionMaterial(style), PRCityMaterialId.Road_Raw, rot);

                    return new CellMaterialAssignment(ResolveWhiteEdgeMaterial(style), PRCityMaterialId.Road_Raw, rot);
                }

                // Open T-junction entry on opposite side
                return new CellMaterialAssignment(ResolveWhiteIntersectionMaterial(settings.defaultStreetLaneStyle), PRCityMaterialId.Road_Raw, rot);
            }

            // 6. 0-Edge Borders (Interior multi-lane road cell or 4-way intersection interior)
            return ClassifyInteriorRoad(coord, flowMask, grid, settings);
        }

        private static CellMaterialAssignment ClassifyInteriorRoad(
            Vector2Int coord,
            int flowMask,
            Dictionary<Vector2Int, CityCellDTO> grid,
            PRCityMaterialSettings settings)
        {
            // Inspect all 4 neighbor edges
            int yellowMask = 0;
            int whiteMask = 0;

            int[] dirs = { DirW, DirS, DirE, DirN };
            foreach (int dir in dirs)
            {
                CityCellDTO nb = GetNeighbor(coord, dir, grid);
                if (!IsRoadLike(nb))
                    continue;

                int nbFlow = GetVehicularFlowMask(nb);
                if (AreOpposingParallelLanes(flowMask, nbFlow, dir))
                    yellowMask |= dir;
                else if (AreSameDirectionParallelLanes(flowMask, nbFlow, dir))
                    whiteMask |= dir;
            }

            // Case A: 4-lane two-way highway inner lane (Yellow opposing edge + White same-dir edge on opposite side!)
            // Canonical Road_Highway_Mixed_* has Yellow on Right (u=1) and White on Left (u=0).
            if (CountBits(yellowMask) == 1)
            {
                int oppOfYellow = OppositeDir(yellowMask);
                int rot = RightEdgeRotation(yellowMask);

                if ((whiteMask & oppOfYellow) != 0)
                {
                    PRCityMaterialId mixedMat = settings.highwaySameDirStyle switch
                    {
                        LaneDashStyle.Long => PRCityMaterialId.Road_Highway_Mixed_Long,
                        LaneDashStyle.Solid => PRCityMaterialId.Road_Highway_Mixed_Solid,
                        _ => PRCityMaterialId.Road_Highway_Mixed_Short
                    };
                    return new CellMaterialAssignment(mixedMat, PRCityMaterialId.Road_Raw, rot);
                }

                PRCityMaterialId yellowInner = settings.useDoubleYellowOnOpposingHighway
                    ? PRCityMaterialId.Road_Highway_Inner1_DoubleSolid
                    : PRCityMaterialId.Road_Highway_Inner1_Solid;
                return new CellMaterialAssignment(yellowInner, PRCityMaterialId.Road_Raw, rot);
            }

            // Case B: Middle lane of 3-lane one-way avenue (White seams on both opposite sides, no crossing axis)
            if (whiteMask == (DirW | DirE))
                return new CellMaterialAssignment(ResolveWhiteInner2Material(settings.highwaySameDirStyle), PRCityMaterialId.Road_Raw, rotationStepsCW: 0);
            if (whiteMask == (DirN | DirS))
                return new CellMaterialAssignment(ResolveWhiteInner2Material(settings.highwaySameDirStyle), PRCityMaterialId.Road_Raw, rotationStepsCW: 1);

            // Case C: Single white parallel lane seam (e.g., interior lane next to a junction opening)
            if (CountBits(whiteMask) == 1)
            {
                int rot = RightEdgeRotation(whiteMask);
                return new CellMaterialAssignment(ResolveWhiteInner1Material(settings.highwaySameDirStyle), PRCityMaterialId.Road_Raw, rot);
            }

            // Case D: True 4-way intersection interior -> Clean raw asphalt
            return new CellMaterialAssignment(PRCityMaterialId.Road_Raw, PRCityMaterialId.Road_Raw, rotationStepsCW: 0);
        }

        private static bool TryClassifyStopBar(
            Vector2Int coord,
            int borderMask,
            int flowMask,
            Dictionary<Vector2Int, CityCellDTO> grid,
            out CellMaterialAssignment assignment)
        {
            assignment = default;

            // Find a travel direction that leads directly into a CROSSWALK
            int approachDir = 0;

            bool onlyPosX = (flowMask & DirE) != 0 && (flowMask & DirW) == 0;
            bool onlyNegX = (flowMask & DirW) != 0 && (flowMask & DirE) == 0;
            bool onlyPosZ = (flowMask & DirN) != 0 && (flowMask & DirS) == 0;
            bool onlyNegZ = (flowMask & DirS) != 0 && (flowMask & DirN) == 0;

            if (onlyPosZ && IsCrosswalk(GetNeighbor(coord, DirN, grid))) approachDir = DirN;
            else if (onlyNegZ && IsCrosswalk(GetNeighbor(coord, DirS, grid))) approachDir = DirS;
            else if (onlyPosX && IsCrosswalk(GetNeighbor(coord, DirE, grid))) approachDir = DirE;
            else if (onlyNegX && IsCrosswalk(GetNeighbor(coord, DirW, grid))) approachDir = DirW;
            else if (borderMask == (DirW | DirE))
            {
                // 1-cell vertical alley approaching a crosswalk
                if (IsCrosswalk(GetNeighbor(coord, DirN, grid))) approachDir = DirN;
                else if (IsCrosswalk(GetNeighbor(coord, DirS, grid))) approachDir = DirS;
            }
            else if (borderMask == (DirN | DirS))
            {
                // 1-cell horizontal alley approaching a crosswalk
                if (IsCrosswalk(GetNeighbor(coord, DirE, grid))) approachDir = DirE;
                else if (IsCrosswalk(GetNeighbor(coord, DirW, grid))) approachDir = DirW;
            }

            if (approachDir == 0)
                return false;

            // Do not place a stop bar if the cell has a curb border blocking the crosswalk edge itself
            if ((borderMask & approachDir) != 0)
                return false;

            // Canonical StopBar has the stop bar near Top (N), Left border at W, Right seam at E.
            int rot = TopEdgeRotation(approachDir);
            int leftWorldDir = RotateDirCW(DirW, rot);
            int rightWorldDir = RotateDirCW(DirE, rot);

            bool hasLeftBorder = (borderMask & leftWorldDir) != 0;
            bool hasRightBorder = (borderMask & rightWorldDir) != 0;

            if (hasLeftBorder && hasRightBorder)
            {
                assignment = new CellMaterialAssignment(PRCityMaterialId.Road_StopBar_Alley, PRCityMaterialId.Road_Raw, rot, flipU: false);
                return true;
            }
            if (hasLeftBorder)
            {
                assignment = new CellMaterialAssignment(PRCityMaterialId.Road_StopBar_Bordered, PRCityMaterialId.Road_Raw, rot, flipU: false);
                return true;
            }
            if (hasRightBorder)
            {
                // Mirror horizontally so Can-Left border moves to Right while Can-Top stop bar stays on approachDir!
                assignment = new CellMaterialAssignment(PRCityMaterialId.Road_StopBar_Bordered, PRCityMaterialId.Road_Raw, rot, flipU: true);
                return true;
            }

            assignment = new CellMaterialAssignment(PRCityMaterialId.Road_StopBar_Inner, PRCityMaterialId.Road_Raw, rot, flipU: false);
            return true;
        }

        private static bool AreOpposingParallelLanes(int flowA, int flowB, int dirFromAToB)
        {
            int oppDir = OppositeDir(dirFromAToB);

            // Opposing lanes must NOT allow lane-changing across the divider between them
            if ((flowA & dirFromAToB) != 0 || (flowB & oppDir) != 0)
                return false;

            // Parallel axis is perpendicular to dirFromAToB
            bool sharedEdgeIsNS = (dirFromAToB == DirN || dirFromAToB == DirS);
            if (sharedEdgeIsNS)
            {
                // Parallel axis is East/West
                bool aEastOnly = (flowA & DirE) != 0 && (flowA & DirW) == 0;
                bool aWestOnly = (flowA & DirW) != 0 && (flowA & DirE) == 0;
                bool bEastOnly = (flowB & DirE) != 0 && (flowB & DirW) == 0;
                bool bWestOnly = (flowB & DirW) != 0 && (flowB & DirE) == 0;
                return (aEastOnly && bWestOnly) || (aWestOnly && bEastOnly);
            }
            else
            {
                // Parallel axis is North/South
                bool aNorthOnly = (flowA & DirN) != 0 && (flowA & DirS) == 0;
                bool aSouthOnly = (flowA & DirS) != 0 && (flowA & DirN) == 0;
                bool bNorthOnly = (flowB & DirN) != 0 && (flowB & DirS) == 0;
                bool bSouthOnly = (flowB & DirS) != 0 && (flowB & DirN) == 0;
                return (aNorthOnly && bSouthOnly) || (aSouthOnly && bNorthOnly);
            }
        }

        private static bool AreSameDirectionParallelLanes(int flowA, int flowB, int dirFromAToB)
        {
            int oppDir = OppositeDir(dirFromAToB);

            // At least one cell should permit lateral lane change across the shared seam
            bool canCross = (flowA & dirFromAToB) != 0 || (flowB & oppDir) != 0;
            if (!canCross)
                return false;

            bool sharedEdgeIsNS = (dirFromAToB == DirN || dirFromAToB == DirS);
            if (sharedEdgeIsNS)
            {
                bool aEast = (flowA & DirE) != 0 && (flowA & DirW) == 0;
                bool aWest = (flowA & DirW) != 0 && (flowA & DirE) == 0;
                bool bEast = (flowB & DirE) != 0 && (flowB & DirW) == 0;
                bool bWest = (flowB & DirW) != 0 && (flowB & DirE) == 0;
                return (aEast && bEast) || (aWest && bWest);
            }
            else
            {
                bool aNorth = (flowA & DirN) != 0 && (flowA & DirS) == 0;
                bool aSouth = (flowA & DirS) != 0 && (flowA & DirN) == 0;
                bool bNorth = (flowB & DirN) != 0 && (flowB & DirS) == 0;
                bool bSouth = (flowB & DirS) != 0 && (flowB & DirN) == 0;
                return (aNorth && bNorth) || (aSouth && bSouth);
            }
        }

        private static bool IsCrossJunctionNeighbor(Vector2Int coord, int oppDir, int borderDir, Dictionary<Vector2Int, CityCellDTO> grid)
        {
            // Checks if the cell 2 steps across has no border and opens into a crossing road
            Vector2Int oppCoord = coord + DirToOffset(oppDir);
            CityCellDTO further = GetNeighbor(oppCoord, oppDir, grid);
            if (!IsRoadLike(further))
                return false;

            // Check if the further neighbor has crossing flow perpendicular to the corridor
            int furtherFlow = GetVehicularFlowMask(further);
            bool corridorNS = (borderDir == DirW || borderDir == DirE);
            if (corridorNS)
                return (furtherFlow & DirE) != 0 && (furtherFlow & DirW) != 0 && ((furtherFlow & DirN) != 0 || (furtherFlow & DirS) != 0);
            else
                return (furtherFlow & DirN) != 0 && (furtherFlow & DirS) != 0 && ((furtherFlow & DirE) != 0 || (furtherFlow & DirW) != 0);
        }

        private static PRCityMaterialId ResolveAlleyMaterial(AlleyMarkingMode mode)
        {
            return mode switch
            {
                AlleyMarkingMode.WhiteShort  => PRCityMaterialId.Road_WhiteLane_Alley_Short,
                AlleyMarkingMode.WhiteLong   => PRCityMaterialId.Road_WhiteLane_Alley_Long,
                AlleyMarkingMode.WhiteSolid  => PRCityMaterialId.Road_WhiteLane_Alley_Solid,
                AlleyMarkingMode.YellowShort => PRCityMaterialId.Road_Highway_Alley_Short,
                AlleyMarkingMode.YellowLong  => PRCityMaterialId.Road_Highway_Alley_Long,
                AlleyMarkingMode.YellowSolid => PRCityMaterialId.Road_Highway_Alley_Solid,
                _                            => PRCityMaterialId.Road_Border_2Parallel
            };
        }

        private static PRCityMaterialId ResolveWhiteEdgeMaterial(LaneDashStyle style)
        {
            return style switch
            {
                LaneDashStyle.Long  => PRCityMaterialId.Road_WhiteLane_Edge_Long,
                LaneDashStyle.Solid => PRCityMaterialId.Road_WhiteLane_Edge_Solid,
                _                   => PRCityMaterialId.Road_WhiteLane_Edge_Short
            };
        }

        private static PRCityMaterialId ResolveWhiteInner1Material(LaneDashStyle style)
        {
            return style switch
            {
                LaneDashStyle.Long  => PRCityMaterialId.Road_WhiteLane_Inner1_Long,
                LaneDashStyle.Solid => PRCityMaterialId.Road_WhiteLane_Inner1_Solid,
                _                   => PRCityMaterialId.Road_WhiteLane_Inner1_Short
            };
        }

        private static PRCityMaterialId ResolveWhiteInner2Material(LaneDashStyle style)
        {
            return style switch
            {
                LaneDashStyle.Long  => PRCityMaterialId.Road_WhiteLane_Inner2_Long,
                LaneDashStyle.Solid => PRCityMaterialId.Road_WhiteLane_Inner2_Solid,
                _                   => PRCityMaterialId.Road_WhiteLane_Inner2_Short
            };
        }

        private static PRCityMaterialId ResolveWhiteIntersectionMaterial(LaneDashStyle style)
        {
            return style switch
            {
                LaneDashStyle.Long  => PRCityMaterialId.Road_WhiteLane_Intersection_Long,
                LaneDashStyle.Solid => PRCityMaterialId.Road_WhiteLane_Intersection_Solid,
                _                   => PRCityMaterialId.Road_WhiteLane_Intersection_Short
            };
        }

        private static void MapBorderMaskToCanonical(
            int mask,
            PRCityMaterialId rawId,
            PRCityMaterialId edge1Id,
            PRCityMaterialId parallel2Id,
            PRCityMaterialId corner2Id,
            PRCityMaterialId edge3Id,
            PRCityMaterialId edge4Id,
            out PRCityMaterialId matId,
            out int rotStepsCW)
        {
            switch (mask)
            {
                case 0:                     matId = rawId;       rotStepsCW = 0; break;

                // 1 edge (Can = W)
                case DirW:                  matId = edge1Id;     rotStepsCW = 0; break;
                case DirN:                  matId = edge1Id;     rotStepsCW = 1; break;
                case DirE:                  matId = edge1Id;     rotStepsCW = 2; break;
                case DirS:                  matId = edge1Id;     rotStepsCW = 3; break;

                // 2 parallel edges (Can = W + E)
                case DirW | DirE:           matId = parallel2Id; rotStepsCW = 0; break;
                case DirN | DirS:           matId = parallel2Id; rotStepsCW = 1; break;

                // 2 adjacent corner edges (Can = W + S)
                case DirW | DirS:           matId = corner2Id;   rotStepsCW = 0; break;
                case DirW | DirN:           matId = corner2Id;   rotStepsCW = 1; break;
                case DirE | DirN:           matId = corner2Id;   rotStepsCW = 2; break;
                case DirS | DirE:           matId = corner2Id;   rotStepsCW = 3; break;

                // 3 edges (Can = W + S + E, open = N)
                case DirW | DirS | DirE:    matId = edge3Id;     rotStepsCW = 0; break;
                case DirW | DirS | DirN:    matId = edge3Id;     rotStepsCW = 1; break;
                case DirW | DirE | DirN:    matId = edge3Id;     rotStepsCW = 2; break;
                case DirS | DirE | DirN:    matId = edge3Id;     rotStepsCW = 3; break;

                // 4 edges
                default:                    matId = edge4Id;     rotStepsCW = 0; break;
            }
        }

        // Rotation that maps Canonical Left (W) to targetDir
        private static int SingleEdgeRotation(int targetDir)
        {
            return targetDir switch
            {
                DirW => 0,
                DirN => 1,
                DirE => 2,
                DirS => 3,
                _    => 0
            };
        }

        // Rotation that maps Canonical Right (E) to targetDir
        private static int RightEdgeRotation(int targetDir)
        {
            return targetDir switch
            {
                DirE => 0,
                DirS => 1,
                DirW => 2,
                DirN => 3,
                _    => 0
            };
        }

        // Rotation that maps Canonical Top (N) to targetDir
        private static int TopEdgeRotation(int targetDir)
        {
            return targetDir switch
            {
                DirN => 0,
                DirE => 1,
                DirS => 2,
                DirW => 3,
                _    => 0
            };
        }

        private static int RotateDirCW(int dir, int stepsCW)
        {
            int s = ((stepsCW % 4) + 4) % 4;
            int d = dir;
            for (int i = 0; i < s; i++)
            {
                d = d switch
                {
                    DirW => DirN,
                    DirN => DirE,
                    DirE => DirS,
                    DirS => DirW,
                    _    => d
                };
            }
            return d;
        }

        private static int OppositeDir(int dir)
        {
            return dir switch
            {
                DirW => DirE,
                DirE => DirW,
                DirN => DirS,
                DirS => DirN,
                _    => 0
            };
        }

        private static Vector2Int DirToOffset(int dir)
        {
            return dir switch
            {
                DirW => new Vector2Int(-1, 0),
                DirE => new Vector2Int(1, 0),
                DirS => new Vector2Int(0, -1),
                DirN => new Vector2Int(0, 1),
                _    => Vector2Int.zero
            };
        }

        private static CityCellDTO GetNeighbor(Vector2Int coord, int dir, Dictionary<Vector2Int, CityCellDTO> grid)
        {
            grid.TryGetValue(coord + DirToOffset(dir), out CityCellDTO nb);
            return nb;
        }

        private static bool IsCrosswalk(CityCellDTO cell)
        {
            return cell != null && cell.cell_type == "CROSSWALK";
        }

        private static bool IsRoadLike(CityCellDTO cell)
        {
            return cell != null && (cell.cell_type == "ROAD" || cell.cell_type == "FOOTBRIDGE");
        }

        private static int GetVehicularFlowMask(CityCellDTO cell)
        {
            if (cell == null)
                return 0;
            if (cell.flow != null && cell.flow.Length > 0)
                return ParseDirectionMask(cell.flow);
            return ParseDirectionMask(cell.vehicular_flows);
        }

        private static int ParseDirectionMask(string[] dirs)
        {
            if (dirs == null)
                return 0;

            int mask = 0;
            for (int i = 0; i < dirs.Length; i++)
            {
                switch (dirs[i])
                {
                    case "X_NEGATIVE": mask |= DirW; break;
                    case "Z_NEGATIVE": mask |= DirS; break;
                    case "X_POSITIVE": mask |= DirE; break;
                    case "Z_POSITIVE": mask |= DirN; break;
                }
            }
            return mask;
        }

        private static int CountBits(int mask)
        {
            int count = 0;
            while (mask != 0)
            {
                count += mask & 1;
                mask >>= 1;
            }
            return count;
        }

        private static bool TryResolveGridCoord(ProBuilderMesh pbMesh, out Vector2Int coord)
        {
            // Fast path: parse trailing "_{x}_{z}" from object name (e.g., ROAD_12_33, PAVEMENT_0_34)
            string name = pbMesh.gameObject.name;
            string[] parts = name.Split('_');
            if (parts.Length >= 3
                && int.TryParse(parts[parts.Length - 2], out int nx)
                && int.TryParse(parts[parts.Length - 1], out int nz))
            {
                coord = new Vector2Int(nx, nz);
                return true;
            }

            // Fallback: derive from localPosition / CellSize
            Vector3 pos = pbMesh.transform.localPosition;
            coord = new Vector2Int(Mathf.RoundToInt(pos.x / CellSize), Mathf.RoundToInt(pos.z / CellSize));
            return true;
        }

        public static void ApplyMaterialsAndTopUV(ProBuilderMesh pbMesh, Material topMat, Material sideMat, int rotStepsCW, bool flipU)
        {
            var faces = pbMesh.faces;
            var topFaces = new List<Face>(1);
            var sideFaces = new List<Face>(faces.Count);

            for (int i = 0; i < faces.Count; i++)
            {
                Face f = faces[i];
                Vector3 normal = UnityEngine.ProBuilder.Math.Normal(pbMesh, f);
                if (normal.y > 0.85f)
                    topFaces.Add(f);
                else
                    sideFaces.Add(f);
            }

            if (sideFaces.Count > 0)
                pbMesh.SetMaterial(sideFaces, sideMat);
            if (topFaces.Count > 0)
                pbMesh.SetMaterial(topFaces, topMat);

            // Set deterministic manual [0,1]^2 UVs on top face(s)
            IList<Vector3> positions = pbMesh.positions;
            IList<Vector2> existingUVs = pbMesh.textures;
            Vector2[] uvs = new Vector2[pbMesh.vertexCount];
            if (existingUVs != null && existingUVs.Count == uvs.Length)
            {
                for (int i = 0; i < uvs.Length; i++)
                    uvs[i] = existingUVs[i];
            }

            int r = ((rotStepsCW % 4) + 4) % 4;
            foreach (Face topFace in topFaces)
            {
                topFace.manualUV = true;
                var idxs = topFace.distinctIndexes;

                float minX = float.MaxValue, maxX = float.MinValue;
                float minZ = float.MaxValue, maxZ = float.MinValue;
                for (int i = 0; i < idxs.Count; i++)
                {
                    Vector3 p = positions[idxs[i]];
                    if (p.x < minX) minX = p.x;
                    if (p.x > maxX) maxX = p.x;
                    if (p.z < minZ) minZ = p.z;
                    if (p.z > maxZ) maxZ = p.z;
                }

                float spanX = Mathf.Max(0.0001f, maxX - minX);
                float spanZ = Mathf.Max(0.0001f, maxZ - minZ);

                for (int i = 0; i < idxs.Count; i++)
                {
                    int vi = idxs[i];
                    Vector3 p = positions[vi];
                    float u0 = (p.x - minX) / spanX; // 0 = X-, 1 = X+
                    float v0 = (p.z - minZ) / spanZ; // 0 = Z-, 1 = Z+

                    float ur, vr;
                    switch (r)
                    {
                        case 1:  ur = 1f - v0; vr = u0;      break; // 90° CW
                        case 2:  ur = 1f - u0; vr = 1f - v0; break; // 180°
                        case 3:  ur = v0;      vr = 1f - u0; break; // 270° CW
                        default: ur = u0;      vr = v0;      break; // 0°
                    }

                    if (flipU)
                        ur = 1f - ur;

                    uvs[vi] = new Vector2(ur, vr);
                }
            }

            pbMesh.textures = uvs;
            pbMesh.ToMesh();
            pbMesh.Refresh();
        }

        private static void TransformTopFaceUVsInPlace(ProBuilderMesh pbMesh, int deltaStepsCW, bool flipHorizontal)
        {
            var faces = pbMesh.faces;
            IList<Vector2> existingUVs = pbMesh.textures;
            if (existingUVs == null || existingUVs.Count != pbMesh.vertexCount)
                return;

            Vector2[] uvs = new Vector2[pbMesh.vertexCount];
            for (int i = 0; i < uvs.Length; i++)
                uvs[i] = existingUVs[i];

            int r = ((deltaStepsCW % 4) + 4) % 4;
            for (int fIdx = 0; fIdx < faces.Count; fIdx++)
            {
                Face f = faces[fIdx];
                if (UnityEngine.ProBuilder.Math.Normal(pbMesh, f).y <= 0.85f)
                    continue;

                f.manualUV = true;
                var idxs = f.distinctIndexes;

                // If top-face UVs are outside [0,1] (e.g. default ProBuilder Tile unwrap), normalize from local (x,z) first
                bool needsNormalize = false;
                for (int i = 0; i < idxs.Count; i++)
                {
                    Vector2 check = uvs[idxs[i]];
                    if (check.x < -0.01f || check.x > 1.01f || check.y < -0.01f || check.y > 1.01f)
                    {
                        needsNormalize = true;
                        break;
                    }
                }

                if (needsNormalize)
                {
                    IList<Vector3> positions = pbMesh.positions;
                    float minX = float.MaxValue, maxX = float.MinValue;
                    float minZ = float.MaxValue, maxZ = float.MinValue;
                    for (int i = 0; i < idxs.Count; i++)
                    {
                        Vector3 p = positions[idxs[i]];
                        if (p.x < minX) minX = p.x;
                        if (p.x > maxX) maxX = p.x;
                        if (p.z < minZ) minZ = p.z;
                        if (p.z > maxZ) maxZ = p.z;
                    }
                    float spanX = Mathf.Max(0.0001f, maxX - minX);
                    float spanZ = Mathf.Max(0.0001f, maxZ - minZ);
                    for (int i = 0; i < idxs.Count; i++)
                    {
                        int vi = idxs[i];
                        Vector3 p = positions[vi];
                        uvs[vi] = new Vector2((p.x - minX) / spanX, (p.z - minZ) / spanZ);
                    }
                }

                for (int i = 0; i < idxs.Count; i++)
                {
                    int vi = idxs[i];
                    Vector2 uv = uvs[vi];
                    float u = uv.x;
                    float v = uv.y;

                    if (r == 1)      { float nu = 1f - v; float nv = u;      u = nu; v = nv; }
                    else if (r == 2) { float nu = 1f - u; float nv = 1f - v; u = nu; v = nv; }
                    else if (r == 3) { float nu = v;      float nv = 1f - u; u = nu; v = nv; }

                    if (flipHorizontal)
                        u = 1f - u;

                    uvs[vi] = new Vector2(u, v);
                }
            }

            pbMesh.textures = uvs;
            pbMesh.ToMesh();
            pbMesh.Refresh();
        }
    }
}
