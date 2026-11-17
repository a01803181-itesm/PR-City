# PR City Agents

* [Pedestrians](#pedestrians)
* Pedestrian Traffic Lights
* Vehicular Traffic Lights
* Driver

## Agents Architecture

### Pedestrians

#### Sensing limitations

* Vision to up to $1$ meter
* Frontal vision (blind in all other directions) ranging from $0°$ to $90°$ in $Y$ axis

#### Capabilities

* Walk $1$ step ahead per time step
* Stand up during a time step
* Able to recognise a pedestrian's back or front profile
* Able to recognise a pedestrian traffic light
* Able to distinguish the three colours of a pedestrian traffic light (red, yellow, and green)
* Able to distinguish a pavement from a road
* Rotate $90°$ about the $Y$ axis per time step

#### Flow

| Flow           | Number | Criteria                                                                                                                                                                                                                                         | Leads to        | Action                              |
| -------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------- | ----------------------------------- |
| -              | 3      | **NO** pedestrian traffic light **OR** (pedestrian traffic light **AND** in yellow) **OR** (pedestrian traffic light **AND** in green) **OR** pavement continues **AND** **NO** pedestrian ahead | $\Rightarrow$ | Walk $1$ step ahead               |
| $\downarrow$ | 2      | **NO** pedestrian traffic light **AND** (end of pavement ahead **OR** another pedestrian in front facing their front profile)                                                                                                  | $\Rightarrow$ | Turn $90°$ to a random direction |
| +              | 1      | (Pedestrian traffic light **AND** in red) **OR** another pedestrian in front facing their back profile                                                                                                                               | $\Rightarrow$ | Stand up                            |

![pavement_shapes.png](pavement_shapes.png)
**Figure 1.** *All possible pedestrian pavement shapes*

### Pedestrian Traffic Lights

#### Sensing Limitations

* Vision to up to $10$ meters
* Frontal vision (blind in all other directions) ranging from $0°$ to $90°$ in $Y$ axis
* Hear neighbour vehicular traffic lights in a scope of $10$ radial meters
* Hear neighbour pedestrian traffic lights in a scope of $10$ radial meters

#### Capabilities

* Able to recognise pedestrians
* Able to distinguish pedestrians' front and back profiles, and, therefore, their flow of walking
* Able to change its lights from green to yellow
* Able to change its lights from yellow to red
* Able to change its lights from red to green
* Speak to vehicular traffic lights in a scope of $10$ radial meters
* Speak to pedestrian traffic lights in a scope of $10$ radial meters

#### Flow

| Flow | Number | Criteria                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Leads to        | Action                                                                                                                                                                                                                       |
| ---- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|      | 2      | **FIX ME:**<br />`this` detects `this.pedestrians` $\ge 1$ **AND** { [ hears **NO** neighbour traffic light alert ] **OR** [ `this` hears `other` *vehicular* traffic light alert **AND** (`this.pedestrians` $\ge$ `other.vehicles` **AND** `this.flow_axis` $\neq$ `other.flow_axis`) ] **OR** [ `this` hears `other` *pedestrian* traffic light alert **AND** (`this.pedestrians` $\gt$ `other.pedestrians`) ] } | $\Rightarrow$ | Turn its lights to green **AND** emit $1$ message to all other neighbour traffic lights (regardless their type) within its $10$ radial meters scope with the data `this.pedestrians` **AND** `this.flow` |
| +    | 1      | `this` hears `other` *vehicular* traffic light alerting of detecting `other.vehicles` **AND** `other.vehicles` $\gt$ `this.pedestrians` **AND** `this.flow_axis` $\neq$ `other.flow_axis`                                                                                                                                                                                                                                                                               | $\Rightarrow$ | `this` turns its lights to red                                                                                                                                                                                             |

> [!IMPORTANT]
> At the moment, all traffic lights (regardless their type) remain as **reactive agents**, thus, they lack of memory and environment awareness, solely relying to immediate sensing stimulus (outer messages and vision). Therefore, the traffic lights will not be able to count the time nor change their lights to yellow, purely being able to change their lights to red and green (and viceversa) by their senses (current vehicles/pedestrian congestion and outer messages).
