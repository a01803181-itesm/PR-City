# PR City Agents

* [Pedestrians](#pedestrians)
* Pedestrian Traffic Lights
* Vehicular Traffic Lights
* Driver

## Agents Architecture

### Pedestrians

#### Sensing limitations

* Vision to up to $1$ meter
* Frontal vision (blind in all other directions) ranging from $0°$ to $90°$

#### Capabilities

* Walk one step ahead per time step
* Stand up during a time step
* Able to recognise a pedestrian's back or front profile
* Able to recognise a pedestrian traffic light
* Able to distinguish the three colours of a pedestrian traffic light (red, yellow, and green)
* Able to distinguish a pavement from a road
* Rotate 90 degrees about the Y axis per time step

#### Flow

| Flow         | Number | Criteria                                                                                                                                                                                         | Leads to      | Action                           |
| ------------ | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------- | -------------------------------- |
| -            | 3      | **NO** pedestrian traffic light **OR** (pedestrian traffic light **AND** in yellow) **OR** (pedestrian traffic light **AND** in green) **OR** pavement continues **AND** **NO** pedestrian ahead | $\Rightarrow$ | Walk one step ahead              |
| $\downarrow$ | 2      | **NO** pedestrian traffic light **AND** (end of pavement ahead **OR** another pedestrian in front facing their front profile)                                                                    | $\Rightarrow$ | Turn $90°$ to a random direction |
| +            | 1      | (Pedestrian traffic light **AND** in red) **OR** another pedestrian in front facing their back profile                                                                                           | $\Rightarrow$ | Stand                            |

![pavement_shapes.png](pavement_shapes.png)
**Figure 1.** *All possible pedestrian pavement shapes*
