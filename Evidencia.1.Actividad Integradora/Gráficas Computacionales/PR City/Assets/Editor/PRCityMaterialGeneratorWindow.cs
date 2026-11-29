using UnityEditor;
using UnityEngine;

namespace PRCity.EditorTools
{
    public class PRCityMaterialGeneratorWindow : EditorWindow
    {
        private static readonly int[] ResolutionOptions = { 256, 512, 1024 };
        private static readonly string[] ResolutionLabels = { "256 x 256 (Fast)", "512 x 512 (Recommended)", "1024 x 1024 (High Detail)" };

        private PRCityMaterialSettings m_Settings;
        private Vector2 m_ScrollPos;

        private bool m_FoldTextures = true;
        private bool m_FoldColors = true;
        private bool m_FoldDimensions = false;
        private bool m_FoldAutoAssign = true;
        private bool m_FoldManualTools = true;

        [MenuItem("PR-City/Material Generator Window", priority = 10)]
        public static void ShowWindow()
        {
            var window = GetWindow<PRCityMaterialGeneratorWindow>("PR-City Materials");
            window.minSize = new Vector2(400f, 540f);
            window.Show();
        }

        [MenuItem("PR-City/Generate All Road & Pavement Materials", priority = 11)]
        public static void QuickGenerateAllMaterials()
        {
            var settings = PRCityMaterialSettings.Load();
            PRCityTexturePainter.GenerateAll(settings);
        }

        [MenuItem("PR-City/Auto-Apply Custom Materials to PRCity_Skeleton", priority = 12)]
        public static void QuickAutoApplyMaterials()
        {
            var settings = PRCityMaterialSettings.Load();
            PRCityMaterialAutoAssigner.ApplyToSceneSkeleton(settings);
        }

        private void OnEnable()
        {
            m_Settings = PRCityMaterialSettings.Load();
        }

        private void OnGUI()
        {
            if (m_Settings == null)
                m_Settings = PRCityMaterialSettings.Load();

            DrawHeader();

            m_ScrollPos = EditorGUILayout.BeginScrollView(m_ScrollPos);
            EditorGUI.BeginChangeCheck();

            DrawTexturesSection();
            DrawColorsSection();
            DrawDimensionsSection();
            DrawAutoAssignSection();

            if (EditorGUI.EndChangeCheck())
                m_Settings.Save();

            EditorGUILayout.Space(8f);
            DrawActionsSection();

            EditorGUILayout.Space(6f);
            DrawManualToolsSection();

            EditorGUILayout.EndScrollView();
        }

        private void DrawHeader()
        {
            EditorGUILayout.Space(4f);
            using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
            {
                EditorGUILayout.LabelField("PR-City Road & Pavement Material Generator", EditorStyles.boldLabel);
                bool generated = PRCityMaterialCatalog.AreCustomMaterialsGenerated();
                string status = generated
                    ? $"Status: {PRCityMaterialCatalog.All.Count} canonical URP materials ready in {PRCityMaterialCatalog.GeneratedMaterialsRoot}"
                    : $"Status: Not generated yet ({PRCityMaterialCatalog.All.Count} canonical materials will be created)";
                EditorGUILayout.LabelField(status, EditorStyles.miniLabel);
            }
            EditorGUILayout.Space(2f);
        }

        private void DrawTexturesSection()
        {
            m_FoldTextures = EditorGUILayout.BeginFoldoutHeaderGroup(m_FoldTextures, "Base Textures & Resolution");
            if (m_FoldTextures)
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
                {
                    m_Settings.roadBaseTexturePath = TextureAssetField("Road Base Texture", m_Settings.roadBaseTexturePath);
                    m_Settings.roadNormalTexturePath = TextureAssetField("Road Normal Map (Optional)", m_Settings.roadNormalTexturePath);
                    EditorGUILayout.Space(4f);
                    m_Settings.pavementBaseTexturePath = TextureAssetField("Pavement Base Texture", m_Settings.pavementBaseTexturePath);
                    m_Settings.pavementNormalTexturePath = TextureAssetField("Pavement Normal Map (Optional)", m_Settings.pavementNormalTexturePath);

                    EditorGUILayout.Space(4f);
                    int resIdx = System.Array.IndexOf(ResolutionOptions, m_Settings.textureResolution);
                    if (resIdx < 0) resIdx = 1;
                    resIdx = EditorGUILayout.Popup("Output Resolution", resIdx, ResolutionLabels);
                    m_Settings.textureResolution = ResolutionOptions[resIdx];

                    EditorGUILayout.Space(4f);
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        if (GUILayout.Button("Auto-Detect Project Textures"))
                        {
                            m_Settings.AutoDetectProjectTextures();
                            m_Settings.Save();
                        }
                        if (GUILayout.Button("Reset All Settings"))
                        {
                            if (EditorUtility.DisplayDialog("Reset Settings", "Reset all PR-City Material Generator settings to defaults?", "Reset", "Cancel"))
                            {
                                m_Settings = PRCityMaterialSettings.CreateDefaults();
                                m_Settings.Save();
                            }
                        }
                    }

                    EditorGUILayout.HelpBox(
                        "Leave any Base Texture empty to synthesize clean procedural asphalt/concrete noise automatically. Source textures do NOT need Read/Write enabled.",
                        MessageType.None
                    );
                }
            }
            EditorGUILayout.EndFoldoutHeaderGroup();
        }

        private void DrawColorsSection()
        {
            m_FoldColors = EditorGUILayout.BeginFoldoutHeaderGroup(m_FoldColors, "Color Palette & Contrast Preview");
            if (m_FoldColors)
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
                {
                    m_Settings.roadTint = EditorGUILayout.ColorField("Road Asphalt Tint", m_Settings.roadTint);
                    m_Settings.roadBorderColor = EditorGUILayout.ColorField("Road Curb Border (Grey)", m_Settings.roadBorderColor);
                    m_Settings.whiteLaneColor = EditorGUILayout.ColorField("White Fine Lane", m_Settings.whiteLaneColor);
                    m_Settings.yellowHighwayColor = EditorGUILayout.ColorField("Yellow Highway Lane", m_Settings.yellowHighwayColor);
                    m_Settings.crosswalkColor = EditorGUILayout.ColorField("Crosswalk Stripes", m_Settings.crosswalkColor);
                    EditorGUILayout.Space(4f);
                    m_Settings.pavementTint = EditorGUILayout.ColorField("Pavement Concrete Tint", m_Settings.pavementTint);
                    m_Settings.pavementBorderColor = EditorGUILayout.ColorField("Pavement Border (White)", m_Settings.pavementBorderColor);

                    EditorGUILayout.Space(6f);
                    EditorGUILayout.LabelField("Contrast Strip (Road | Road Border | Pavement | Pav Border | White | Yellow)", EditorStyles.miniLabel);
                    Rect barRect = GUILayoutUtility.GetRect(10f, 22f, GUILayout.ExpandWidth(true));
                    Color[] swatches =
                    {
                        m_Settings.roadTint,
                        m_Settings.roadBorderColor,
                        m_Settings.pavementTint,
                        m_Settings.pavementBorderColor,
                        m_Settings.whiteLaneColor,
                        m_Settings.yellowHighwayColor
                    };
                    float w = barRect.width / swatches.Length;
                    for (int i = 0; i < swatches.Length; i++)
                    {
                        Rect r = new Rect(barRect.x + i * w, barRect.y, w - 2f, barRect.height);
                        EditorGUI.DrawRect(r, swatches[i]);
                    }
                }
            }
            EditorGUILayout.EndFoldoutHeaderGroup();
        }

        private void DrawDimensionsSection()
        {
            m_FoldDimensions = EditorGUILayout.BeginFoldoutHeaderGroup(m_FoldDimensions, "Line, Border, Crosswalk & Surface Styling");
            if (m_FoldDimensions)
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
                {
                    EditorGUILayout.LabelField("Borders & Lanes (fraction of 4m cell)", EditorStyles.boldLabel);
                    m_Settings.roadBorderWidth = EditorGUILayout.Slider("Road Curb Border Width", m_Settings.roadBorderWidth, 0.02f, 0.14f);
                    m_Settings.pavementBorderWidth = EditorGUILayout.Slider("Pavement Border Width", m_Settings.pavementBorderWidth, 0.02f, 0.14f);
                    m_Settings.whiteLaneWidth = EditorGUILayout.Slider("White Fine Lane Width", m_Settings.whiteLaneWidth, 0.015f, 0.07f);
                    m_Settings.yellowLaneWidth = EditorGUILayout.Slider("Yellow Highway Lane Width", m_Settings.yellowLaneWidth, 0.025f, 0.09f);
                    m_Settings.doubleYellowGap = EditorGUILayout.Slider("Double-Yellow Center Gap", m_Settings.doubleYellowGap, 0.008f, 0.05f);

                    EditorGUILayout.Space(4f);
                    EditorGUILayout.LabelField("Dash & Stop Bar Geometry", EditorStyles.boldLabel);
                    m_Settings.shortDashLength = EditorGUILayout.Slider("Short Dash Length", m_Settings.shortDashLength, 0.15f, 0.60f);
                    m_Settings.longDashLength = EditorGUILayout.Slider("Long Dash Length", m_Settings.longDashLength, 0.45f, 0.92f);
                    m_Settings.stopBarWidth = EditorGUILayout.Slider("Stop Bar Thickness", m_Settings.stopBarWidth, 0.05f, 0.20f);
                    m_Settings.stopBarInset = EditorGUILayout.Slider("Stop Bar Edge Inset", m_Settings.stopBarInset, 0.01f, 0.15f);

                    EditorGUILayout.Space(4f);
                    EditorGUILayout.LabelField("Crosswalk (Abbey Road)", EditorStyles.boldLabel);
                    m_Settings.crosswalkStripeCount = EditorGUILayout.IntSlider("Zebra Stripe Count", m_Settings.crosswalkStripeCount, 3, 8);
                    m_Settings.crosswalkStripeFill = EditorGUILayout.Slider("Stripe Boldness (Fill)", m_Settings.crosswalkStripeFill, 0.35f, 0.72f);
                    m_Settings.crosswalkSideMargin = EditorGUILayout.Slider("Stripe End Margin", m_Settings.crosswalkSideMargin, 0.0f, 0.18f);

                    EditorGUILayout.Space(4f);
                    EditorGUILayout.LabelField("Paint Realism & URP Surface", EditorStyles.boldLabel);
                    m_Settings.paintOpacity = EditorGUILayout.Slider("Paint Opacity", m_Settings.paintOpacity, 0.65f, 1.0f);
                    m_Settings.paintGrainInfluence = EditorGUILayout.Slider("Surface Grain Bleed", m_Settings.paintGrainInfluence, 0.0f, 0.40f);
                    m_Settings.roadSmoothness = EditorGUILayout.Slider("Road Smoothness", m_Settings.roadSmoothness, 0.0f, 0.6f);
                    m_Settings.pavementSmoothness = EditorGUILayout.Slider("Pavement Smoothness", m_Settings.pavementSmoothness, 0.0f, 0.6f);
                    m_Settings.roadNormalScale = EditorGUILayout.Slider("Road Normal Strength", m_Settings.roadNormalScale, 0.0f, 2.0f);
                }
            }
            EditorGUILayout.EndFoldoutHeaderGroup();
        }

        private void DrawAutoAssignSection()
        {
            m_FoldAutoAssign = EditorGUILayout.BeginFoldoutHeaderGroup(m_FoldAutoAssign, "city.json Auto-Assignment Rules");
            if (m_FoldAutoAssign)
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
                {
                    m_Settings.defaultStreetLaneStyle = (LaneDashStyle)EditorGUILayout.EnumPopup("2-Lane Street Dash Style", m_Settings.defaultStreetLaneStyle);
                    m_Settings.highwaySameDirStyle = (LaneDashStyle)EditorGUILayout.EnumPopup("Multi-Lane Avenue/Highway Dash", m_Settings.highwaySameDirStyle);
                    m_Settings.alleyMarkingMode = (AlleyMarkingMode)EditorGUILayout.EnumPopup("1-Cell Alley Center Line", m_Settings.alleyMarkingMode);
                    m_Settings.useDoubleYellowOnOpposingHighway = EditorGUILayout.Toggle("Double-Yellow Opposing Divider", m_Settings.useDoubleYellowOnOpposingHighway);
                    m_Settings.enableStopBarsBeforeCrosswalks = EditorGUILayout.Toggle("Stop Bars Before Crosswalks", m_Settings.enableStopBarsBeforeCrosswalks);
                    m_Settings.enableTurnMarkings = EditorGUILayout.Toggle("Curved Guide Lines on 90° Turns", m_Settings.enableTurnMarkings);
                }
            }
            EditorGUILayout.EndFoldoutHeaderGroup();
        }

        private void DrawActionsSection()
        {
            using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
            {
                EditorGUILayout.LabelField("Generate & Apply", EditorStyles.boldLabel);

                Color prevBg = GUI.backgroundColor;
                GUI.backgroundColor = new Color(0.45f, 0.85f, 0.55f);
                if (GUILayout.Button($"1. Generate / Update All {PRCityMaterialCatalog.All.Count} Materials", GUILayout.Height(34f)))
                {
                    m_Settings.Save();
                    PRCityTexturePainter.GenerateAll(m_Settings);
                }
                GUI.backgroundColor = prevBg;

                EditorGUILayout.Space(4f);
                bool ready = PRCityMaterialCatalog.AreCustomMaterialsGenerated();
                using (new EditorGUI.DisabledScope(!ready))
                {
                    if (GUILayout.Button("2. Auto-Apply Materials to PRCity_Skeleton in Scene", GUILayout.Height(30f)))
                    {
                        m_Settings.Save();
                        PRCityMaterialAutoAssigner.ApplyToSceneSkeleton(m_Settings);
                    }
                }

                EditorGUILayout.Space(4f);
                if (GUILayout.Button("Generate All & Auto-Apply to Scene (One-Click)", GUILayout.Height(26f)))
                {
                    m_Settings.Save();
                    PRCityTexturePainter.GenerateAll(m_Settings);
                    PRCityMaterialAutoAssigner.ApplyToSceneSkeleton(m_Settings);
                }
            }
        }

        private void DrawManualToolsSection()
        {
            m_FoldManualTools = EditorGUILayout.BeginFoldoutHeaderGroup(m_FoldManualTools, "Manual Block UV & Asset Shortcuts");
            if (m_FoldManualTools)
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
                {
                    EditorGUILayout.LabelField("Selected ProBuilder Block(s) Top-Face UV:", EditorStyles.miniLabel);
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        if (GUILayout.Button("Rotate -90° (CCW)"))
                            PRCityMaterialAutoAssigner.RotateSelectedTopUVs(3);
                        if (GUILayout.Button("Rotate +90° (CW)"))
                            PRCityMaterialAutoAssigner.RotateSelectedTopUVs(1);
                        if (GUILayout.Button("Flip (Mirror)"))
                            PRCityMaterialAutoAssigner.FlipSelectedTopUVs();
                    }

                    EditorGUILayout.Space(4f);
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        if (GUILayout.Button("Ping Materials Folder"))
                            PingFolder(PRCityMaterialCatalog.GeneratedMaterialsRoot);
                        if (GUILayout.Button("Ping Textures Folder"))
                            PingFolder(PRCityMaterialCatalog.GeneratedTexturesRoot);
                    }
                }
            }
            EditorGUILayout.EndFoldoutHeaderGroup();
        }

        private static string TextureAssetField(string label, string currentPath)
        {
            Texture2D currentTex = string.IsNullOrEmpty(currentPath)
                ? null
                : AssetDatabase.LoadAssetAtPath<Texture2D>(currentPath);

            Texture2D picked = (Texture2D)EditorGUILayout.ObjectField(label, currentTex, typeof(Texture2D), false);
            return picked != null ? AssetDatabase.GetAssetPath(picked) : "";
        }

        private static void PingFolder(string assetFolderPath)
        {
            var obj = AssetDatabase.LoadAssetAtPath<Object>(assetFolderPath);
            if (obj != null)
                EditorGUIUtility.PingObject(obj);
            else
                Debug.Log($"[PR-City] Folder not created yet: {assetFolderPath}");
        }
    }
}
