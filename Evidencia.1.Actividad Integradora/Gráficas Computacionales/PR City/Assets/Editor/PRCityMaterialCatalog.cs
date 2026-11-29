using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace PRCity.EditorTools
{
    public enum LaneDashStyle
    {
        Short,
        Long,
        Solid
    }

    public enum AlleyMarkingMode
    {
        None,
        WhiteShort,
        WhiteLong,
        WhiteSolid,
        YellowShort,
        YellowLong,
        YellowSolid
    }

    public enum PRCityMaterialId
    {
        // 1. Road — Base & Curb-Bordered (6)
        Road_Raw,
        Road_Border_1Edge,
        Road_Border_2Parallel,
        Road_Border_2Corner,
        Road_Border_3Edge,
        Road_Border_4Edge,

        // 2. Road — White Fine Lanes (21)
        Road_WhiteLane_Edge_Short,
        Road_WhiteLane_Edge_Long,
        Road_WhiteLane_Edge_Solid,

        Road_WhiteLane_Alley_Short,
        Road_WhiteLane_Alley_Long,
        Road_WhiteLane_Alley_Solid,

        Road_WhiteLane_Turn_Short,
        Road_WhiteLane_Turn_Long,
        Road_WhiteLane_Turn_Solid,

        Road_WhiteLane_Inner1_Short,
        Road_WhiteLane_Inner1_Long,
        Road_WhiteLane_Inner1_Solid,

        Road_WhiteLane_Inner2_Short,
        Road_WhiteLane_Inner2_Long,
        Road_WhiteLane_Inner2_Solid,

        Road_WhiteLane_Intersection_Short,
        Road_WhiteLane_Intersection_Long,
        Road_WhiteLane_Intersection_Solid,

        Road_StopBar_Bordered,
        Road_StopBar_Inner,
        Road_StopBar_Alley,

        // 3. Road — Yellow Highway Lanes (15)
        Road_Highway_Bordered_Short,
        Road_Highway_Bordered_Long,
        Road_Highway_Bordered_Solid,

        Road_Highway_Inner1_Short,
        Road_Highway_Inner1_Long,
        Road_Highway_Inner1_Solid,
        Road_Highway_Inner1_DoubleSolid,

        Road_Highway_Mixed_Short,
        Road_Highway_Mixed_Long,
        Road_Highway_Mixed_Solid,

        Road_Highway_Alley_Short,
        Road_Highway_Alley_Long,
        Road_Highway_Alley_Solid,

        Road_Highway_Turn,
        Road_Highway_Intersection,

        // 4. Pavement — White-Bordered Concrete (6)
        Pavement_Raw,
        Pavement_Border_1Edge,
        Pavement_Border_2Parallel,
        Pavement_Border_2Corner,
        Pavement_Border_3Edge,
        Pavement_Border_4Edge,

        // 5. Crosswalk — Abbey Road (1)
        Crosswalk_AbbeyRoad
    }

    public readonly struct PRCityMaterialDescriptor
    {
        public readonly PRCityMaterialId Id;
        public readonly string CategoryFolder;
        public readonly string BaseName;
        public readonly bool IsPavement;

        public string TextureAssetPath =>
            $"{PRCityMaterialCatalog.GeneratedTexturesRoot}/{CategoryFolder}/Tex_{BaseName}.png";

        public string MaterialAssetPath =>
            $"{PRCityMaterialCatalog.GeneratedMaterialsRoot}/{CategoryFolder}/Mat_{BaseName}.mat";

        public PRCityMaterialDescriptor(PRCityMaterialId id, string categoryFolder, string baseName, bool isPavement = false)
        {
            Id = id;
            CategoryFolder = categoryFolder;
            BaseName = baseName;
            IsPavement = isPavement;
        }
    }

    [Serializable]
    public class PRCityMaterialSettings
    {
        private const string EditorPrefsKey = "PRCity_MaterialGeneratorSettings_v1";

        // Default project texture paths
        public const string DefaultRoadBasePath = "Assets/Textures/Santiago/asfalto/Asphalt 02_BaseColor.png";
        public const string DefaultRoadNormalPath = "Assets/Textures/Santiago/asfalto/Asphalt 02_Normal.png";
        public const string DefaultRoadMaskPath = "Assets/Textures/Santiago/asfalto/Asphalt 02_MaskMap.png";
        public const string DefaultPavementBasePath = "Assets/Textures/Cassandra/asfalto/concrete_3.png";

        // Base textures (stored as Unity asset paths for reliable persistence)
        public string roadBaseTexturePath = DefaultRoadBasePath;
        public string roadNormalTexturePath = DefaultRoadNormalPath;
        public string roadMaskTexturePath = DefaultRoadMaskPath;
        public string pavementBaseTexturePath = DefaultPavementBasePath;
        public string pavementNormalTexturePath = "";

        public int textureResolution = 512;

        // Tints & Colors (designed for strong visual separation between Road, Road Border, Pavement, and Pavement Border)
        public Color roadTint = new Color(0.27f, 0.28f, 0.31f, 1f);
        public Color pavementTint = new Color(0.76f, 0.77f, 0.79f, 1f);

        public Color roadBorderColor = new Color(0.49f, 0.51f, 0.55f, 1f);
        public Color whiteLaneColor = new Color(0.95f, 0.96f, 0.97f, 1f);
        public Color yellowHighwayColor = new Color(0.95f, 0.76f, 0.16f, 1f);
        public Color pavementBorderColor = new Color(0.97f, 0.97f, 0.96f, 1f);
        public Color crosswalkColor = new Color(0.96f, 0.96f, 0.95f, 1f);

        // Line & border dimensions (normalized fraction of a 4m cell)
        public float roadBorderWidth = 0.055f;
        public float pavementBorderWidth = 0.055f;
        public float whiteLaneWidth = 0.030f;
        public float yellowLaneWidth = 0.044f;
        public float doubleYellowGap = 0.022f;

        // Dash lengths (normalized fraction of cell length along lane)
        public float shortDashLength = 0.36f;
        public float longDashLength = 0.72f;

        // Stop bar & Crosswalk
        public float stopBarWidth = 0.105f;
        public float stopBarInset = 0.055f;
        public int crosswalkStripeCount = 5;
        public float crosswalkStripeFill = 0.56f;
        public float crosswalkSideMargin = 0.065f;

        // Surface realism
        public float paintOpacity = 0.93f;
        public float paintGrainInfluence = 0.16f;
        public float roadSmoothness = 0.22f;
        public float pavementSmoothness = 0.18f;
        public float roadNormalScale = 0.75f;

        // Auto-assignment preferences
        public LaneDashStyle defaultStreetLaneStyle = LaneDashStyle.Short;
        public LaneDashStyle highwaySameDirStyle = LaneDashStyle.Long;
        public bool useDoubleYellowOnOpposingHighway = true;
        public AlleyMarkingMode alleyMarkingMode = AlleyMarkingMode.WhiteShort;
        public bool enableStopBarsBeforeCrosswalks = true;
        public bool enableTurnMarkings = true;

        public void AutoDetectProjectTextures()
        {
            roadBaseTexturePath = PickFirstExistingAsset(
                DefaultRoadBasePath,
                "Assets/Textures/Giancarlo/Asfalto/asphalt_1.png",
                "Assets/Textures/César/Asfalto/asphalt_6.png"
            );
            roadNormalTexturePath = PickFirstExistingAsset(DefaultRoadNormalPath);
            roadMaskTexturePath = PickFirstExistingAsset(DefaultRoadMaskPath);
            pavementBaseTexturePath = PickFirstExistingAsset(
                DefaultPavementBasePath,
                "Assets/Textures/Alexander/Camino/concrete_8.png",
                "Assets/Textures/Alexander/Camino/concrete_7.png"
            );
            pavementNormalTexturePath = "";
        }

        private static string PickFirstExistingAsset(params string[] paths)
        {
            foreach (string p in paths)
            {
                if (!string.IsNullOrEmpty(p) && AssetDatabase.LoadAssetAtPath<Texture2D>(p) != null)
                    return p;
            }
            return "";
        }

        public static PRCityMaterialSettings Load()
        {
            if (EditorPrefs.HasKey(EditorPrefsKey))
            {
                try
                {
                    string json = EditorPrefs.GetString(EditorPrefsKey);
                    var loaded = JsonUtility.FromJson<PRCityMaterialSettings>(json);
                    if (loaded != null)
                        return loaded;
                }
                catch
                {
                    // Fall back to defaults below
                }
            }

            var settings = new PRCityMaterialSettings();
            settings.AutoDetectProjectTextures();
            return settings;
        }

        public void Save()
        {
            EditorPrefs.SetString(EditorPrefsKey, JsonUtility.ToJson(this));
        }

        public static PRCityMaterialSettings CreateDefaults()
        {
            var settings = new PRCityMaterialSettings();
            settings.AutoDetectProjectTextures();
            return settings;
        }
    }

    public static class PRCityMaterialCatalog
    {
        public const string GeneratedMaterialsRoot = "Assets/Materials/City";
        public const string GeneratedTexturesRoot = "Assets/Textures/Generated/City";

        private static readonly PRCityMaterialDescriptor[] s_AllDescriptors =
        {
            // 1. Road — Base & Curb-Bordered (6)
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Raw,              "Road/Bordered", "Road_Raw"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Border_1Edge,     "Road/Bordered", "Road_Border_1Edge"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Border_2Parallel, "Road/Bordered", "Road_Border_2Parallel"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Border_2Corner,   "Road/Bordered", "Road_Border_2Corner"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Border_3Edge,     "Road/Bordered", "Road_Border_3Edge"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Border_4Edge,     "Road/Bordered", "Road_Border_4Edge"),

            // 2. Road — White Fine Lanes (21)
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Edge_Short,         "Road/WhiteLane", "Road_WhiteLane_Edge_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Edge_Long,          "Road/WhiteLane", "Road_WhiteLane_Edge_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Edge_Solid,         "Road/WhiteLane", "Road_WhiteLane_Edge_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Alley_Short,        "Road/WhiteLane", "Road_WhiteLane_Alley_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Alley_Long,         "Road/WhiteLane", "Road_WhiteLane_Alley_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Alley_Solid,        "Road/WhiteLane", "Road_WhiteLane_Alley_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Turn_Short,         "Road/WhiteLane", "Road_WhiteLane_Turn_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Turn_Long,          "Road/WhiteLane", "Road_WhiteLane_Turn_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Turn_Solid,         "Road/WhiteLane", "Road_WhiteLane_Turn_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner1_Short,       "Road/WhiteLane", "Road_WhiteLane_Inner1_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner1_Long,        "Road/WhiteLane", "Road_WhiteLane_Inner1_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner1_Solid,       "Road/WhiteLane", "Road_WhiteLane_Inner1_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner2_Short,       "Road/WhiteLane", "Road_WhiteLane_Inner2_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner2_Long,        "Road/WhiteLane", "Road_WhiteLane_Inner2_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Inner2_Solid,       "Road/WhiteLane", "Road_WhiteLane_Inner2_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Intersection_Short, "Road/WhiteLane", "Road_WhiteLane_Intersection_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Intersection_Long,  "Road/WhiteLane", "Road_WhiteLane_Intersection_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_WhiteLane_Intersection_Solid, "Road/WhiteLane", "Road_WhiteLane_Intersection_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_StopBar_Bordered,             "Road/WhiteLane", "Road_StopBar_Bordered"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_StopBar_Inner,                "Road/WhiteLane", "Road_StopBar_Inner"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_StopBar_Alley,                "Road/WhiteLane", "Road_StopBar_Alley"),

            // 3. Road — Yellow Highway Lanes (15)
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Bordered_Short,       "Road/HighwayYellow", "Road_Highway_Bordered_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Bordered_Long,        "Road/HighwayYellow", "Road_Highway_Bordered_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Bordered_Solid,       "Road/HighwayYellow", "Road_Highway_Bordered_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Inner1_Short,         "Road/HighwayYellow", "Road_Highway_Inner1_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Inner1_Long,          "Road/HighwayYellow", "Road_Highway_Inner1_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Inner1_Solid,         "Road/HighwayYellow", "Road_Highway_Inner1_Solid"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Inner1_DoubleSolid,   "Road/HighwayYellow", "Road_Highway_Inner1_DoubleSolid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Mixed_Short,          "Road/HighwayYellow", "Road_Highway_Mixed_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Mixed_Long,           "Road/HighwayYellow", "Road_Highway_Mixed_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Mixed_Solid,          "Road/HighwayYellow", "Road_Highway_Mixed_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Alley_Short,          "Road/HighwayYellow", "Road_Highway_Alley_Short"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Alley_Long,           "Road/HighwayYellow", "Road_Highway_Alley_Long"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Alley_Solid,          "Road/HighwayYellow", "Road_Highway_Alley_Solid"),

            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Turn,                 "Road/HighwayYellow", "Road_Highway_Turn"),
            new PRCityMaterialDescriptor(PRCityMaterialId.Road_Highway_Intersection,         "Road/HighwayYellow", "Road_Highway_Intersection"),

            // 4. Pavement — White-Bordered Concrete (6)
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Raw,              "Pavement", "Pavement_Raw",              isPavement: true),
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Border_1Edge,     "Pavement", "Pavement_Border_1Edge",     isPavement: true),
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Border_2Parallel, "Pavement", "Pavement_Border_2Parallel", isPavement: true),
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Border_2Corner,   "Pavement", "Pavement_Border_2Corner",   isPavement: true),
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Border_3Edge,     "Pavement", "Pavement_Border_3Edge",     isPavement: true),
            new PRCityMaterialDescriptor(PRCityMaterialId.Pavement_Border_4Edge,     "Pavement", "Pavement_Border_4Edge",     isPavement: true),

            // 5. Crosswalk — Abbey Road (1)
            new PRCityMaterialDescriptor(PRCityMaterialId.Crosswalk_AbbeyRoad,       "Crosswalk", "Crosswalk_AbbeyRoad")
        };

        private static Dictionary<PRCityMaterialId, PRCityMaterialDescriptor> s_Lookup;

        public static IReadOnlyList<PRCityMaterialDescriptor> All => s_AllDescriptors;

        public static PRCityMaterialDescriptor Get(PRCityMaterialId id)
        {
            if (s_Lookup == null)
            {
                s_Lookup = new Dictionary<PRCityMaterialId, PRCityMaterialDescriptor>(s_AllDescriptors.Length);
                foreach (var desc in s_AllDescriptors)
                    s_Lookup[desc.Id] = desc;
            }
            return s_Lookup[id];
        }

        public static Material LoadMaterial(PRCityMaterialId id)
        {
            return AssetDatabase.LoadAssetAtPath<Material>(Get(id).MaterialAssetPath);
        }

        public static bool AreCustomMaterialsGenerated()
        {
            return LoadMaterial(PRCityMaterialId.Road_Raw) != null
                && LoadMaterial(PRCityMaterialId.Pavement_Raw) != null
                && LoadMaterial(PRCityMaterialId.Crosswalk_AbbeyRoad) != null;
        }

        public static void EnsureAssetFolderRecursive(string folderPath)
        {
            if (string.IsNullOrEmpty(folderPath))
                return;

            string normalized = folderPath.Replace("\\", "/").TrimEnd('/');
            if (AssetDatabase.IsValidFolder(normalized))
                return;

            string[] parts = normalized.Split('/');
            string current = parts[0]; // "Assets"
            for (int i = 1; i < parts.Length; i++)
            {
                string next = $"{current}/{parts[i]}";
                if (!AssetDatabase.IsValidFolder(next))
                {
                    AssetDatabase.CreateFolder(current, parts[i]);
                }
                current = next;
            }
        }
    }
}
