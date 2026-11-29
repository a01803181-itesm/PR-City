using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace PRCity.EditorTools
{
    public static class PRCityTexturePainter
    {
        public static int GenerateAll(PRCityMaterialSettings settings)
        {
            if (settings == null)
                settings = PRCityMaterialSettings.Load();

            int res = Mathf.Clamp(settings.textureResolution, 128, 2048);

            // Ensure output folders exist
            PRCityMaterialCatalog.EnsureAssetFolderRecursive(PRCityMaterialCatalog.GeneratedTexturesRoot);
            PRCityMaterialCatalog.EnsureAssetFolderRecursive(PRCityMaterialCatalog.GeneratedMaterialsRoot);

            foreach (var desc in PRCityMaterialCatalog.All)
            {
                PRCityMaterialCatalog.EnsureAssetFolderRecursive($"{PRCityMaterialCatalog.GeneratedTexturesRoot}/{desc.CategoryFolder}");
                PRCityMaterialCatalog.EnsureAssetFolderRecursive($"{PRCityMaterialCatalog.GeneratedMaterialsRoot}/{desc.CategoryFolder}");
            }

            // Sample base textures once (non-destructive GPU readback, works even when source is not Read/Write enabled)
            Texture2D roadSrc = AssetDatabase.LoadAssetAtPath<Texture2D>(settings.roadBaseTexturePath);
            Texture2D pavSrc = AssetDatabase.LoadAssetAtPath<Texture2D>(settings.pavementBaseTexturePath);
            Texture2D roadNormal = AssetDatabase.LoadAssetAtPath<Texture2D>(settings.roadNormalTexturePath);
            Texture2D pavNormal = AssetDatabase.LoadAssetAtPath<Texture2D>(settings.pavementNormalTexturePath);

            Color[] roadBasePixels = SampleOrSynthesizeBase(roadSrc, res, settings.roadTint, isPavement: false);
            Color[] pavBasePixels = SampleOrSynthesizeBase(pavSrc, res, settings.pavementTint, isPavement: true);

            float[] roadLuma = ComputeNormalizedLuminance(roadBasePixels);
            float[] pavLuma = ComputeNormalizedLuminance(pavBasePixels);

            var all = PRCityMaterialCatalog.All;
            int total = all.Count;

            try
            {
                // Pass 1: Render and write all PNGs to disk
                Texture2D workTex = new Texture2D(res, res, TextureFormat.RGBA32, false, false);
                Color[] buffer = new Color[res * res];

                try
                {
                    for (int i = 0; i < total; i++)
                    {
                        var desc = all[i];
                        EditorUtility.DisplayProgressBar(
                            "PR-City Material Generator (1/3)",
                            $"Painting texture {i + 1}/{total}: Tex_{desc.BaseName}.png",
                            (float)i / total
                        );

                        Color[] srcPixels = desc.IsPavement ? pavBasePixels : roadBasePixels;
                        float[] srcLuma = desc.IsPavement ? pavLuma : roadLuma;
                        Array.Copy(srcPixels, buffer, buffer.Length);

                        PaintPattern(desc.Id, buffer, srcLuma, res, settings);

                        workTex.SetPixels(buffer);
                        workTex.Apply(false, false);

                        byte[] pngBytes = workTex.EncodeToPNG();
                        string fullDiskPath = AssetPathToFullPath(desc.TextureAssetPath);
                        string dir = Path.GetDirectoryName(fullDiskPath);
                        if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                            Directory.CreateDirectory(dir);

                        File.WriteAllBytes(fullDiskPath, pngBytes);
                    }
                }
                finally
                {
                    UnityEngine.Object.DestroyImmediate(workTex);
                }

                // Import all newly written/updated PNGs in a single refresh
                AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);

                // Pass 2: Configure TextureImporters (Clamp wrap mode prevents opposite-edge seam bleed!)
                AssetDatabase.StartAssetEditing();
                try
                {
                    for (int i = 0; i < total; i++)
                    {
                        var desc = all[i];
                        if (i % 5 == 0)
                        {
                            EditorUtility.DisplayProgressBar(
                                "PR-City Material Generator (2/3)",
                                $"Configuring texture importers ({i + 1}/{total})...",
                                (float)i / total
                            );
                        }

                        var importer = AssetImporter.GetAtPath(desc.TextureAssetPath) as TextureImporter;
                        if (importer == null)
                            continue;

                        bool dirty = false;
                        if (importer.textureType != TextureImporterType.Default) { importer.textureType = TextureImporterType.Default; dirty = true; }
                        if (!importer.sRGBTexture) { importer.sRGBTexture = true; dirty = true; }
                        if (importer.wrapMode != TextureWrapMode.Clamp) { importer.wrapMode = TextureWrapMode.Clamp; dirty = true; }
                        if (importer.filterMode != FilterMode.Trilinear) { importer.filterMode = FilterMode.Trilinear; dirty = true; }
                        if (importer.anisoLevel != 8) { importer.anisoLevel = 8; dirty = true; }
                        if (!importer.mipmapEnabled) { importer.mipmapEnabled = true; dirty = true; }
                        if (importer.maxTextureSize != res) { importer.maxTextureSize = res; dirty = true; }
                        if (importer.npotScale != TextureImporterNPOTScale.None) { importer.npotScale = TextureImporterNPOTScale.None; dirty = true; }

                        if (dirty)
                            importer.SaveAndReimport();
                    }
                }
                finally
                {
                    AssetDatabase.StopAssetEditing();
                }

                // Pass 3: Create or update URP Lit materials in-place (preserves GUIDs!)
                Shader litShader = Shader.Find("Universal Render Pipeline/Lit");
                if (litShader == null)
                    litShader = Shader.Find("Standard");

                AssetDatabase.StartAssetEditing();
                try
                {
                    for (int i = 0; i < total; i++)
                    {
                        var desc = all[i];
                        if (i % 5 == 0)
                        {
                            EditorUtility.DisplayProgressBar(
                                "PR-City Material Generator (3/3)",
                                $"Updating URP materials ({i + 1}/{total})...",
                                (float)i / total
                            );
                        }

                        Texture2D bakedTex = AssetDatabase.LoadAssetAtPath<Texture2D>(desc.TextureAssetPath);
                        Material mat = AssetDatabase.LoadAssetAtPath<Material>(desc.MaterialAssetPath);
                        bool isNew = mat == null;

                        if (isNew)
                        {
                            mat = new Material(litShader);
                            mat.name = $"Mat_{desc.BaseName}";
                        }
                        else if (mat.shader != litShader)
                        {
                            mat.shader = litShader;
                        }

                        ConfigureMaterial(
                            mat,
                            bakedTex,
                            desc.IsPavement ? pavNormal : roadNormal,
                            desc.IsPavement ? settings.pavementSmoothness : settings.roadSmoothness,
                            desc.IsPavement ? 0.5f : settings.roadNormalScale
                        );

                        if (isNew)
                            AssetDatabase.CreateAsset(mat, desc.MaterialAssetPath);
                        else
                            EditorUtility.SetDirty(mat);
                    }
                }
                finally
                {
                    AssetDatabase.StopAssetEditing();
                }

                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();
                Debug.Log($"[PR-City] Successfully generated/updated {total} canonical textures & URP materials at {res}x{res}.");
                return total;
            }
            finally
            {
                EditorUtility.ClearProgressBar();
            }
        }

        private static void ConfigureMaterial(Material mat, Texture2D baseMap, Texture2D normalMap, float smoothness, float normalScale)
        {
            if (mat.HasProperty("_BaseMap"))
                mat.SetTexture("_BaseMap", baseMap);
            if (mat.HasProperty("_MainTex"))
                mat.SetTexture("_MainTex", baseMap);

            if (mat.HasProperty("_BaseColor"))
                mat.SetColor("_BaseColor", Color.white);
            if (mat.HasProperty("_Color"))
                mat.SetColor("_Color", Color.white);

            if (mat.HasProperty("_Metallic"))
                mat.SetFloat("_Metallic", 0f);
            if (mat.HasProperty("_Smoothness"))
                mat.SetFloat("_Smoothness", smoothness);
            if (mat.HasProperty("_Glossiness"))
                mat.SetFloat("_Glossiness", smoothness);

            if (mat.HasProperty("_BumpMap"))
            {
                mat.SetTexture("_BumpMap", normalMap);
                if (normalMap != null)
                {
                    mat.EnableKeyword("_NORMALMAP");
                    if (mat.HasProperty("_BumpScale"))
                        mat.SetFloat("_BumpScale", normalScale);
                }
                else
                {
                    mat.DisableKeyword("_NORMALMAP");
                }
            }

            // Enable GPU Instancing for strong rendering performance across 2000+ city cells
            mat.enableInstancing = true;
        }

        private static Color[] SampleOrSynthesizeBase(Texture2D source, int res, Color tint, bool isPavement)
        {
            Color[] pixels = new Color[res * res];

            if (source != null)
            {
                RenderTexture rt = RenderTexture.GetTemporary(res, res, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                RenderTexture prev = RenderTexture.active;
                try
                {
                    Graphics.Blit(source, rt);
                    RenderTexture.active = rt;
                    Texture2D temp = new Texture2D(res, res, TextureFormat.RGBA32, false, false);
                    try
                    {
                        temp.ReadPixels(new Rect(0, 0, res, res), 0, 0);
                        temp.Apply(false, false);
                        Color[] sampled = temp.GetPixels();
                        for (int i = 0; i < pixels.Length; i++)
                        {
                            Color c = sampled[i];
                            pixels[i] = new Color(
                                Mathf.Clamp01(c.r * tint.r),
                                Mathf.Clamp01(c.g * tint.g),
                                Mathf.Clamp01(c.b * tint.b),
                                1f
                            );
                        }
                    }
                    finally
                    {
                        UnityEngine.Object.DestroyImmediate(temp);
                    }
                }
                finally
                {
                    RenderTexture.active = prev;
                    RenderTexture.ReleaseTemporary(rt);
                }

                return pixels;
            }

            // Procedural fallback grain (tileable asphalt or concrete noise)
            float grainAmp = isPavement ? 0.06f : 0.085f;
            float baseTone = isPavement ? 0.88f : 0.82f;
            for (int y = 0; y < res; y++)
            {
                float v = (float)y / res;
                for (int x = 0; x < res; x++)
                {
                    float u = (float)x / res;
                    float n1 = Mathf.PerlinNoise(u * 14f + 3.1f, v * 14f + 7.4f);
                    float n2 = Mathf.PerlinNoise(u * 48f + 19.7f, v * 48f + 11.2f);
                    float speck = Hash01(x, y);
                    float val = baseTone + ((n1 - 0.5f) * 0.5f + (n2 - 0.5f) * 0.35f + (speck - 0.5f) * 0.45f) * grainAmp * 2f;

                    // Subtle expansion joint grid on procedural concrete pavement
                    if (isPavement)
                    {
                        float jx = Mathf.Abs((u * 2f) - Mathf.Round(u * 2f));
                        float jy = Mathf.Abs((v * 2f) - Mathf.Round(v * 2f));
                        if (jx < 0.008f || jy < 0.008f)
                            val *= 0.84f;
                    }

                    pixels[y * res + x] = new Color(
                        Mathf.Clamp01(val * tint.r),
                        Mathf.Clamp01(val * tint.g),
                        Mathf.Clamp01(val * tint.b),
                        1f
                    );
                }
            }

            return pixels;
        }

        private static float[] ComputeNormalizedLuminance(Color[] pixels)
        {
            float[] luma = new float[pixels.Length];
            float sum = 0f;
            for (int i = 0; i < pixels.Length; i++)
            {
                float l = pixels[i].r * 0.299f + pixels[i].g * 0.587f + pixels[i].b * 0.114f;
                luma[i] = l;
                sum += l;
            }
            float avg = Mathf.Max(0.001f, sum / pixels.Length);
            for (int i = 0; i < luma.Length; i++)
                luma[i] = Mathf.Clamp(luma[i] / avg, 0.5f, 1.5f);
            return luma;
        }

        private static void PaintPattern(PRCityMaterialId id, Color[] buf, float[] luma, int res, PRCityMaterialSettings s)
        {
            float rb = s.roadBorderWidth;
            float pb = s.pavementBorderWidth;
            float wl = s.whiteLaneWidth;
            float yl = s.yellowLaneWidth;

            switch (id)
            {
                // ---------------- 1. ROAD BASE & CURB-BORDERED ----------------
                case PRCityMaterialId.Road_Raw:
                    break;

                case PRCityMaterialId.Road_Border_1Edge:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, addGutterShadow: true);
                    break;

                case PRCityMaterialId.Road_Border_2Parallel:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, addGutterShadow: true);
                    break;

                case PRCityMaterialId.Road_Border_2Corner:
                    DrawBorders(buf, luma, res, true, true, false, false, rb, s.roadBorderColor, s, addGutterShadow: true);
                    break;

                case PRCityMaterialId.Road_Border_3Edge:
                    DrawBorders(buf, luma, res, true, true, true, false, rb, s.roadBorderColor, s, addGutterShadow: true);
                    break;

                case PRCityMaterialId.Road_Border_4Edge:
                    DrawBorders(buf, luma, res, true, true, true, true, rb, s.roadBorderColor, s, addGutterShadow: true);
                    break;

                // ---------------- 2. ROAD WHITE FINE LANES ----------------
                case PRCityMaterialId.Road_WhiteLane_Edge_Short:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Edge_Long:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Edge_Solid:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, 1f, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_WhiteLane_Alley_Short:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Alley_Long:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Alley_Solid:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, wl, 1f, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_WhiteLane_Turn_Short:
                    DrawBorders(buf, luma, res, true, true, false, false, rb, s.roadBorderColor, s, true);
                    DrawCornerTurnArc(buf, luma, res, wl, LaneDashStyle.Short, s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Turn_Long:
                    DrawBorders(buf, luma, res, true, true, false, false, rb, s.roadBorderColor, s, true);
                    DrawCornerTurnArc(buf, luma, res, wl, LaneDashStyle.Long, s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Turn_Solid:
                    DrawBorders(buf, luma, res, true, true, false, false, rb, s.roadBorderColor, s, true);
                    DrawCornerTurnArc(buf, luma, res, wl, LaneDashStyle.Solid, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_WhiteLane_Inner1_Short:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Inner1_Long:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Inner1_Solid:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, 1f, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_WhiteLane_Inner2_Short:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Inner2_Long:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Inner2_Solid:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, 1f, s.whiteLaneColor, s);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, 1f, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_WhiteLane_Intersection_Short:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawMultiDashSeam(buf, luma, res, onRightEdge: true, wl, tickCount: 3, fillRatio: 0.36f, s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Intersection_Long:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawMultiDashSeam(buf, luma, res, onRightEdge: true, wl, tickCount: 2, fillRatio: 0.58f, s.whiteLaneColor, s);
                    break;
                case PRCityMaterialId.Road_WhiteLane_Intersection_Solid:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, wl, 1f, s.whiteLaneColor, s);
                    break;

                case PRCityMaterialId.Road_StopBar_Bordered:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLaneClipped(buf, luma, res, onRightEdge: true, wl, 0f, 1f - s.stopBarInset - s.stopBarWidth - 0.02f, s.whiteLaneColor, s);
                    DrawStopBar(buf, luma, res, leftInset: rb + 0.02f, rightInset: 0.015f, s);
                    break;

                case PRCityMaterialId.Road_StopBar_Inner:
                    DrawVerticalSeamLaneClipped(buf, luma, res, onRightEdge: false, wl, 0f, 1f - s.stopBarInset - s.stopBarWidth - 0.02f, s.whiteLaneColor, s);
                    DrawVerticalSeamLaneClipped(buf, luma, res, onRightEdge: true, wl, 0f, 1f - s.stopBarInset - s.stopBarWidth - 0.02f, s.whiteLaneColor, s);
                    DrawStopBar(buf, luma, res, leftInset: 0.015f, rightInset: 0.015f, s);
                    break;

                case PRCityMaterialId.Road_StopBar_Alley:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawStopBar(buf, luma, res, leftInset: rb + 0.02f, rightInset: rb + 0.02f, s);
                    break;

                // ---------------- 3. ROAD YELLOW HIGHWAY LANES ----------------
                case PRCityMaterialId.Road_Highway_Bordered_Short:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, DashLen(LaneDashStyle.Short, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Bordered_Long:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, DashLen(LaneDashStyle.Long, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Bordered_Solid:
                    DrawBorders(buf, luma, res, true, false, false, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, 1f, s.yellowHighwayColor, s);
                    break;

                case PRCityMaterialId.Road_Highway_Inner1_Short:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, DashLen(LaneDashStyle.Short, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Inner1_Long:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, DashLen(LaneDashStyle.Long, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Inner1_Solid:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, 1f, s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Inner1_DoubleSolid:
                    DrawDoubleYellowHalf(buf, luma, res, onRightEdge: true, yl * 0.78f, s.doubleYellowGap, s.yellowHighwayColor, s);
                    break;

                case PRCityMaterialId.Road_Highway_Mixed_Short:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, DashLen(LaneDashStyle.Short, s), s.whiteLaneColor, s);
                    DrawHighwayCenterlineOnRight(buf, luma, res, yl, s);
                    break;
                case PRCityMaterialId.Road_Highway_Mixed_Long:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, DashLen(LaneDashStyle.Long, s), s.whiteLaneColor, s);
                    DrawHighwayCenterlineOnRight(buf, luma, res, yl, s);
                    break;
                case PRCityMaterialId.Road_Highway_Mixed_Solid:
                    DrawVerticalSeamLane(buf, luma, res, onRightEdge: false, wl, 1f, s.whiteLaneColor, s);
                    DrawHighwayCenterlineOnRight(buf, luma, res, yl, s);
                    break;

                case PRCityMaterialId.Road_Highway_Alley_Short:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, yl, DashLen(LaneDashStyle.Short, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Alley_Long:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, yl, DashLen(LaneDashStyle.Long, s), s.yellowHighwayColor, s);
                    break;
                case PRCityMaterialId.Road_Highway_Alley_Solid:
                    DrawBorders(buf, luma, res, true, false, true, false, rb, s.roadBorderColor, s, true);
                    DrawVerticalCenteredLane(buf, luma, res, 0.5f, yl, 1f, s.yellowHighwayColor, s);
                    break;

                case PRCityMaterialId.Road_Highway_Turn:
                    DrawBorders(buf, luma, res, true, true, false, false, rb, s.roadBorderColor, s, true);
                    DrawCornerTurnArc(buf, luma, res, yl, LaneDashStyle.Solid, s.yellowHighwayColor, s);
                    break;

                case PRCityMaterialId.Road_Highway_Intersection:
                    DrawMultiDashSeam(buf, luma, res, onRightEdge: true, yl, tickCount: 3, fillRatio: 0.45f, s.yellowHighwayColor, s);
                    break;

                // ---------------- 4. PAVEMENT (WHITE BORDERS) ----------------
                case PRCityMaterialId.Pavement_Raw:
                    break;

                case PRCityMaterialId.Pavement_Border_1Edge:
                    DrawBorders(buf, luma, res, true, false, false, false, pb, s.pavementBorderColor, s, addGutterShadow: false);
                    break;

                case PRCityMaterialId.Pavement_Border_2Parallel:
                    DrawBorders(buf, luma, res, true, false, true, false, pb, s.pavementBorderColor, s, addGutterShadow: false);
                    break;

                case PRCityMaterialId.Pavement_Border_2Corner:
                    DrawBorders(buf, luma, res, true, true, false, false, pb, s.pavementBorderColor, s, addGutterShadow: false);
                    break;

                case PRCityMaterialId.Pavement_Border_3Edge:
                    DrawBorders(buf, luma, res, true, true, true, false, pb, s.pavementBorderColor, s, addGutterShadow: false);
                    break;

                case PRCityMaterialId.Pavement_Border_4Edge:
                    DrawBorders(buf, luma, res, true, true, true, true, pb, s.pavementBorderColor, s, addGutterShadow: false);
                    break;

                // ---------------- 5. CROSSWALK (ABBEY ROAD) ----------------
                case PRCityMaterialId.Crosswalk_AbbeyRoad:
                    DrawAbbeyRoadCrosswalk(buf, luma, res, s);
                    break;
            }
        }

        private static void DrawHighwayCenterlineOnRight(Color[] buf, float[] luma, int res, float yl, PRCityMaterialSettings s)
        {
            if (s.useDoubleYellowOnOpposingHighway)
                DrawDoubleYellowHalf(buf, luma, res, onRightEdge: true, yl * 0.78f, s.doubleYellowGap, s.yellowHighwayColor, s);
            else
                DrawVerticalSeamLane(buf, luma, res, onRightEdge: true, yl, 1f, s.yellowHighwayColor, s);
        }

        private static float DashLen(LaneDashStyle style, PRCityMaterialSettings s)
        {
            return style switch
            {
                LaneDashStyle.Short => Mathf.Clamp(s.shortDashLength, 0.1f, 0.95f),
                LaneDashStyle.Long => Mathf.Clamp(s.longDashLength, 0.15f, 0.98f),
                _ => 1f
            };
        }

        private static void DrawBorders(
            Color[] buf, float[] luma, int res,
            bool left, bool bottom, bool right, bool top,
            float width, Color color, PRCityMaterialSettings s,
            bool addGutterShadow)
        {
            float px = 1f / res;
            float gutterWidth = addGutterShadow ? 0.008f : 0f;
            Color shadowColor = new Color(0.05f, 0.05f, 0.06f, 1f);

            for (int y = 0; y < res; y++)
            {
                float v = (y + 0.5f) / res;
                for (int x = 0; x < res; x++)
                {
                    float u = (x + 0.5f) / res;

                    float mask = 0f;
                    if (left)   mask = Mathf.Max(mask, SmoothStep(width + px, width - px, u));
                    if (right)  mask = Mathf.Max(mask, SmoothStep(1f - width - px, 1f - width + px, u));
                    if (bottom) mask = Mathf.Max(mask, SmoothStep(width + px, width - px, v));
                    if (top)    mask = Mathf.Max(mask, SmoothStep(1f - width - px, 1f - width + px, v));

                    int idx = y * res + x;
                    if (mask > 0.001f)
                    {
                        BlendPaint(buf, luma, idx, color, mask * s.paintOpacity, s.paintGrainInfluence);
                    }
                    else if (addGutterShadow)
                    {
                        float gMask = 0f;
                        float outer = width + gutterWidth;
                        if (left)   gMask = Mathf.Max(gMask, SmoothStep(outer + px, outer - px, u));
                        if (right)  gMask = Mathf.Max(gMask, SmoothStep(1f - outer - px, 1f - outer + px, u));
                        if (bottom) gMask = Mathf.Max(gMask, SmoothStep(outer + px, outer - px, v));
                        if (top)    gMask = Mathf.Max(gMask, SmoothStep(1f - outer - px, 1f - outer + px, v));

                        if (gMask > 0.001f)
                            buf[idx] = Color.Lerp(buf[idx], shadowColor, gMask * 0.35f);
                    }
                }
            }
        }

        private static void DrawVerticalSeamLane(
            Color[] buf, float[] luma, int res,
            bool onRightEdge, float fullWidth, float dashLen,
            Color color, PRCityMaterialSettings s)
        {
            float halfW = fullWidth * 0.5f;
            float uMin = onRightEdge ? (1f - halfW) : 0f;
            float uMax = onRightEdge ? 1f : halfW;

            float vMin = (dashLen >= 0.999f) ? 0f : (0.5f - dashLen * 0.5f);
            float vMax = (dashLen >= 0.999f) ? 1f : (0.5f + dashLen * 0.5f);

            DrawRectAA(buf, luma, res, uMin, uMax, vMin, vMax, color, s, hardLeft: !onRightEdge, hardRight: onRightEdge, hardBottom: dashLen >= 0.999f, hardTop: dashLen >= 0.999f);
        }

        private static void DrawVerticalSeamLaneClipped(
            Color[] buf, float[] luma, int res,
            bool onRightEdge, float fullWidth, float vMin, float vMax,
            Color color, PRCityMaterialSettings s)
        {
            float halfW = fullWidth * 0.5f;
            float uMin = onRightEdge ? (1f - halfW) : 0f;
            float uMax = onRightEdge ? 1f : halfW;
            DrawRectAA(buf, luma, res, uMin, uMax, vMin, vMax, color, s, hardLeft: !onRightEdge, hardRight: onRightEdge, hardBottom: vMin <= 0.001f, hardTop: vMax >= 0.999f);
        }

        private static void DrawVerticalCenteredLane(
            Color[] buf, float[] luma, int res,
            float uCenter, float fullWidth, float dashLen,
            Color color, PRCityMaterialSettings s)
        {
            float halfW = fullWidth * 0.5f;
            float vMin = (dashLen >= 0.999f) ? 0f : (0.5f - dashLen * 0.5f);
            float vMax = (dashLen >= 0.999f) ? 1f : (0.5f + dashLen * 0.5f);

            DrawRectAA(buf, luma, res, uCenter - halfW, uCenter + halfW, vMin, vMax, color, s, hardLeft: false, hardRight: false, hardBottom: dashLen >= 0.999f, hardTop: dashLen >= 0.999f);
        }

        private static void DrawDoubleYellowHalf(
            Color[] buf, float[] luma, int res,
            bool onRightEdge, float singleStripeWidth, float gapBetweenLines,
            Color color, PRCityMaterialSettings s)
        {
            float halfGap = gapBetweenLines * 0.5f;
            float uMin = onRightEdge ? (1f - halfGap - singleStripeWidth) : halfGap;
            float uMax = onRightEdge ? (1f - halfGap) : (halfGap + singleStripeWidth);

            DrawRectAA(buf, luma, res, uMin, uMax, 0f, 1f, color, s, hardLeft: false, hardRight: false, hardBottom: true, hardTop: true);
        }

        private static void DrawMultiDashSeam(
            Color[] buf, float[] luma, int res,
            bool onRightEdge, float fullWidth, int tickCount, float fillRatio,
            Color color, PRCityMaterialSettings s)
        {
            float halfW = fullWidth * 0.5f;
            float uMin = onRightEdge ? (1f - halfW) : 0f;
            float uMax = onRightEdge ? 1f : halfW;

            float pitch = 1f / tickCount;
            float dashH = pitch * fillRatio;

            for (int t = 0; t < tickCount; t++)
            {
                float centerV = (t + 0.5f) * pitch;
                DrawRectAA(buf, luma, res, uMin, uMax, centerV - dashH * 0.5f, centerV + dashH * 0.5f, color, s, hardLeft: !onRightEdge, hardRight: onRightEdge, hardBottom: false, hardTop: false);
            }
        }

        private static void DrawStopBar(Color[] buf, float[] luma, int res, float leftInset, float rightInset, PRCityMaterialSettings s)
        {
            float vMax = 1f - s.stopBarInset;
            float vMin = vMax - s.stopBarWidth;
            DrawRectAA(buf, luma, res, leftInset, 1f - rightInset, vMin, vMax, s.whiteLaneColor, s, hardLeft: false, hardRight: false, hardBottom: false, hardTop: false);
        }

        private static void DrawCornerTurnArc(
            Color[] buf, float[] luma, int res,
            float lineWidth, LaneDashStyle style,
            Color color, PRCityMaterialSettings s)
        {
            // Quarter-circle guide curve sweeping around the open inner corner (1, 1)
            const float cx = 1f;
            const float cy = 1f;
            const float radius = 0.34f;
            float halfW = lineWidth * 0.5f;
            float px = 1.25f / res;

            for (int y = 0; y < res; y++)
            {
                float v = (y + 0.5f) / res;
                for (int x = 0; x < res; x++)
                {
                    float u = (x + 0.5f) / res;
                    float dx = u - cx;
                    float dy = v - cy;
                    float dist = Mathf.Sqrt(dx * dx + dy * dy);
                    float radialDiff = Mathf.Abs(dist - radius);

                    if (radialDiff > halfW + px)
                        continue;

                    float radialMask = SmoothStep(halfW + px, halfW - px, radialDiff);
                    float angularMask = 1f;

                    if (style != LaneDashStyle.Solid)
                    {
                        // Normalized angle t in [0, 1] across the 90° quarter-arc from Top (1-R, 1) to Right (1, 1-R)
                        float angle = Mathf.Atan2(-dy, -dx); // [0, PI/2]
                        float t = angle / (Mathf.PI * 0.5f);

                        if (style == LaneDashStyle.Short)
                        {
                            // Two crisp curved short dashes along the arc
                            float m1 = IntervalMask(t, 0.14f, 0.40f, 0.02f);
                            float m2 = IntervalMask(t, 0.60f, 0.86f, 0.02f);
                            angularMask = Mathf.Max(m1, m2);
                        }
                        else // Long
                        {
                            angularMask = IntervalMask(t, 0.14f, 0.86f, 0.02f);
                        }
                    }

                    float mask = radialMask * angularMask;
                    if (mask > 0.001f)
                        BlendPaint(buf, luma, y * res + x, color, mask * s.paintOpacity, s.paintGrainInfluence);
                }
            }
        }

        private static void DrawAbbeyRoadCrosswalk(Color[] buf, float[] luma, int res, PRCityMaterialSettings s)
        {
            int count = Mathf.Clamp(s.crosswalkStripeCount, 2, 10);
            float fill = Mathf.Clamp(s.crosswalkStripeFill, 0.25f, 0.80f);
            float margin = Mathf.Clamp(s.crosswalkSideMargin, 0f, 0.25f);

            float pitch = 1f / count;
            float barHeight = pitch * fill;

            for (int i = 0; i < count; i++)
            {
                float vCenter = (i + 0.5f) * pitch;
                DrawRectAA(
                    buf, luma, res,
                    margin, 1f - margin,
                    vCenter - barHeight * 0.5f, vCenter + barHeight * 0.5f,
                    s.crosswalkColor, s,
                    hardLeft: margin <= 0.001f, hardRight: margin <= 0.001f,
                    hardBottom: false, hardTop: false
                );
            }
        }

        private static void DrawRectAA(
            Color[] buf, float[] luma, int res,
            float uMin, float uMax, float vMin, float vMax,
            Color color, PRCityMaterialSettings s,
            bool hardLeft, bool hardRight, bool hardBottom, bool hardTop)
        {
            float px = 1f / res;
            int x0 = Mathf.Clamp(Mathf.FloorToInt((uMin - px * 2f) * res), 0, res - 1);
            int x1 = Mathf.Clamp(Mathf.CeilToInt((uMax + px * 2f) * res), 0, res - 1);
            int y0 = Mathf.Clamp(Mathf.FloorToInt((vMin - px * 2f) * res), 0, res - 1);
            int y1 = Mathf.Clamp(Mathf.CeilToInt((vMax + px * 2f) * res), 0, res - 1);

            for (int y = y0; y <= y1; y++)
            {
                float v = (y + 0.5f) / res;
                float mv = 1f;
                if (!hardBottom) mv *= SmoothStep(vMin - px, vMin + px, v);
                else if (v < vMin) mv = 0f;

                if (!hardTop) mv *= SmoothStep(vMax + px, vMax - px, v);
                else if (v > vMax) mv = 0f;

                if (mv <= 0.001f)
                    continue;

                for (int x = x0; x <= x1; x++)
                {
                    float u = (x + 0.5f) / res;
                    float mu = 1f;
                    if (!hardLeft) mu *= SmoothStep(uMin - px, uMin + px, u);
                    else if (u < uMin) mu = 0f;

                    if (!hardRight) mu *= SmoothStep(uMax + px, uMax - px, u);
                    else if (u > uMax) mu = 0f;

                    float mask = mu * mv;
                    if (mask > 0.001f)
                        BlendPaint(buf, luma, y * res + x, color, mask * s.paintOpacity, s.paintGrainInfluence);
                }
            }
        }

        private static void BlendPaint(Color[] buf, float[] luma, int idx, Color paintColor, float alpha, float grainInfluence)
        {
            // Modulate paint slightly by underlying asphalt/concrete grain so markings look naturally painted on the surface
            float grain = Mathf.Lerp(1f, luma[idx], grainInfluence);
            Color modulated = new Color(
                Mathf.Clamp01(paintColor.r * grain),
                Mathf.Clamp01(paintColor.g * grain),
                Mathf.Clamp01(paintColor.b * grain),
                1f
            );

            Color dst = buf[idx];
            buf[idx] = new Color(
                Mathf.Lerp(dst.r, modulated.r, alpha),
                Mathf.Lerp(dst.g, modulated.g, alpha),
                Mathf.Lerp(dst.b, modulated.b, alpha),
                1f
            );
        }

        private static float IntervalMask(float t, float a, float b, float feather)
        {
            return SmoothStep(a - feather, a + feather, t) * SmoothStep(b + feather, b - feather, t);
        }

        private static float SmoothStep(float edge0, float edge1, float x)
        {
            if (Mathf.Approximately(edge0, edge1))
                return x >= edge1 ? 1f : 0f;
            float t = Mathf.Clamp01((x - edge0) / (edge1 - edge0));
            return t * t * (3f - 2f * t);
        }

        private static float Hash01(int x, int y)
        {
            unchecked
            {
                int n = x * 374761393 + y * 668265263;
                n = (n ^ (n >> 13)) * 1274126177;
                n ^= (n >> 16);
                return (n & 0x7FFFFFFF) / (float)0x7FFFFFFF;
            }
        }

        private static string AssetPathToFullPath(string assetPath)
        {
            string projectRoot = Path.GetDirectoryName(Application.dataPath);
            return Path.Combine(projectRoot, assetPath.Replace("/", Path.DirectorySeparatorChar.ToString()));
        }
    }
}
