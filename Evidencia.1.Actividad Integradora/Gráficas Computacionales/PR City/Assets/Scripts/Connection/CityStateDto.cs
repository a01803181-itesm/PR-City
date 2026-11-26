using System;
using System.Collections.Generic;

[Serializable]
public class VehicleDto
{
    public int id;
    public int x;
    public int z;
    public string direction;
}

[Serializable]
public class VtlDto
{
    public int id;
    public int x;
    public int z;
    public string direction;
    public string light;
}

[Serializable]
public class CityStateDto
{
    public int tick;
    public List<VehicleDto> vehicles;
    public List<VtlDto> vtls;
}