using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.ProBuilder;

public static class PRCityProBuilderGenerator
{
    private const string JsonRelativePath = "StreamingAssets/city.json";
    private const string MaterialsFolder = "Assets/Materials/City";
    private const string PrefabsFolder = "Assets/Prefabs";
    private const string PrefabOutputPath = "Assets/Prefabs/PRCity_Skeleton.prefab";

    private const float CellSize = 4.0f;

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
        public int index;
    }

    [MenuItem("PR-City/Generate ProBuilder City Skeleton")]
    public static void GenerateCitySkeleton()
    {
        string fullJsonPath = Path.Combine(Application.dataPath, JsonRelativePath);
        if (!File.Exists(fullJsonPath))
        {
            Debug.LogError($"[PR-City] Could not find city.json at: {fullJsonPath}");
            return;
        }

        string jsonContent = File.ReadAllText(fullJsonPath);
        CityMapDTO mapData = JsonUtility.FromJson<CityMapDTO>(jsonContent);
        if (mapData == null || mapData.cells == null)
        {
            Debug.LogError("[PR-City] Failed to parse city.json.");
            return;
        }

        EnsureFolder("Assets/Materials");
        EnsureFolder(MaterialsFolder);
        EnsureFolder(PrefabsFolder);

        var materials = new Dictionary<string, Material>
        {
            ["ROAD"]         = GetOrCreateMaterial("Mat_Road",         new Color(0.16f, 0.17f, 0.19f)),
            ["CROSSWALK"]    = GetOrCreateMaterial("Mat_Crosswalk",    new Color(0.85f, 0.85f, 0.82f)),
            ["PAVEMENT"]     = GetOrCreateMaterial("Mat_Pavement",     new Color(0.68f, 0.69f, 0.71f)),
            ["MEDIAN_STRIP"] = GetOrCreateMaterial("Mat_MedianStrip",  new Color(0.22f, 0.52f, 0.26f)),
            ["PARK"]         = GetOrCreateMaterial("Mat_Park",         new Color(0.24f, 0.34f, 0.48f)),
            ["BUILDING"]     = GetOrCreateMaterial("Mat_Building",     new Color(0.45f, 0.55f, 0.65f)),
        };

        GameObject existingRoot = GameObject.Find("PRCity_Skeleton");
        if (existingRoot != null)
        {
            Undo.DestroyObjectImmediate(existingRoot);
        }

        GameObject cityRoot = new GameObject("PRCity_Skeleton");
        Undo.RegisterCreatedObjectUndo(cityRoot, "Generate PR-City Skeleton");

        var containers = new Dictionary<string, Transform>();
        foreach (string typeKey in materials.Keys)
        {
            GameObject group = new GameObject(typeKey + "_GROUP");
            group.transform.SetParent(cityRoot.transform, false);
            containers[typeKey] = group.transform;
        }

        try
        {
            int total = mapData.cells.Count;
            for (int i = 0; i < total; i++)
            {
                CityCellDTO cell = mapData.cells[i];
                if (i % 100 == 0)
                {
                    EditorUtility.DisplayProgressBar(
                        "Building PR-City ProBuilder Skeleton",
                        $"Generating cell {i + 1} / {total}...",
                        (float)i / total
                    );
                }

                string type = string.IsNullOrEmpty(cell.cell_type) ? "ROAD" : cell.cell_type;
                if (!materials.ContainsKey(type))
                {
                    materials[type] = GetOrCreateMaterial($"Mat_{type}", Color.magenta);
                    GameObject extraGroup = new GameObject(type + "_GROUP");
                    extraGroup.transform.SetParent(cityRoot.transform, false);
                    containers[type] = extraGroup.transform;
                }

                float height = GetHeightForCellType(type);
                float yCenter = (type == "ROAD") ? (-height * 0.5f) : (height * 0.5f - 0.1f);

                Vector3 size = new Vector3(CellSize, height, CellSize);
                ProBuilderMesh pbMesh = ShapeGenerator.GenerateCube(PivotLocation.Center, size);

                int x = cell.coordinate[0];
                int z = cell.coordinate[1];
                string label = (type == "PARK") ? $"PARK_{cell.index}_{x}_{z}" : $"{type}_{x}_{z}";

                pbMesh.gameObject.name = label;
                pbMesh.transform.SetParent(containers[type], false);
                pbMesh.transform.localPosition = new Vector3(x * CellSize, yCenter, z * CellSize);
                pbMesh.gameObject.isStatic = true;

                pbMesh.SetMaterial(pbMesh.faces, materials[type]);
                pbMesh.ToMesh();
                pbMesh.Refresh();
            }

            if (PRCity.EditorTools.PRCityMaterialCatalog.AreCustomMaterialsGenerated())
            {
                PRCity.EditorTools.PRCityMaterialAutoAssigner.TryApplyToCityRoot(cityRoot);
            }

            AssetDatabase.SaveAssets();

            PrefabUtility.SaveAsPrefabAssetAndConnect(
                cityRoot,
                PrefabOutputPath,
                InteractionMode.AutomatedAction
            );

            Debug.Log($"[PR-City] Successfully generated {total} ProBuilder cells and saved prefab to {PrefabOutputPath}.");
        }
        finally
        {
            EditorUtility.ClearProgressBar();
        }
    }

    private static float GetHeightForCellType(string cellType)
    {
        return cellType switch
        {
            "ROAD"         => 0.10f,
            "CROSSWALK"    => 0.105f,
            "PARK"         => 0.11f,
            "PAVEMENT"     => 0.25f,
            "MEDIAN_STRIP" => 0.25f,
            "BUILDING"     => 3.00f,
            _              => 0.10f,
        };
    }

    private static Material GetOrCreateMaterial(string matName, Color defaultColor)
    {
        string path = $"{MaterialsFolder}/{matName}.mat";
        Material existing = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (existing != null)
            return existing;

        Shader shader = Shader.Find("Universal Render Pipeline/Lit");
        if (shader == null)
            shader = Shader.Find("Standard");

        Material mat = new Material(shader);
        if (mat.HasProperty("_BaseColor"))
            mat.SetColor("_BaseColor", defaultColor);
        else
            mat.color = defaultColor;

        AssetDatabase.CreateAsset(mat, path);
        return mat;
    }

    private static void EnsureFolder(string folderPath)
    {
        if (!AssetDatabase.IsValidFolder(folderPath))
        {
            string parent = Path.GetDirectoryName(folderPath).Replace("\\", "/");
            string newFolder = Path.GetFileName(folderPath);
            AssetDatabase.CreateFolder(parent, newFolder);
        }
    }
}