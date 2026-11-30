# """Traffic light agent definitions (VTL and PTL) for the PR-City simulation."""


# from __future__ import annotations


# from typing import TYPE_CHECKING

# from mesa.discrete_space import Cell, FixedAgent

# if TYPE_CHECKING:
#     from mesa.model import Model

# from model.map.cells import Side, TrafficLightColour


# class TrafficLight(FixedAgent):
#     """Base immobile reactive traffic light agent fixed to a grid cell.

#     Attributes:
#         cell (Cell): Discrete grid cell to which the traffic light is permanently fixed.
#     """

#     __direction: Side
#     __light: TrafficLightColour
#     __index: int

#     def __init__(
#         self,
#         model: Model,
#         cell: Cell,
#         direction: Side,
#         light: TrafficLightColour = TrafficLightColour.YELLOW,
#         index: int = 0,
#     ) -> None:
#         """Initialises a TrafficLight agent on a fixed cell.

#         Args:
#             model (Model): The Mesa model instance managing this agent.
#             cell (Cell): The grid cell where the traffic light is installed.
#             direction (Side): The direction the traffic light faces.
#             light (TrafficLightColour, optional): Initial signal colour.
#                 Defaults to TrafficLightColour.YELLOW.
#             index (int, optional): Logical (non-unique) traffic light index shared
#                 across lanes of the same physical signal. Defaults to 0.
#         """
#         super().__init__(model)
#         self.cell = cell
#         self.__direction = direction
#         self.__light = light
#         self.__index = index

#     @property
#     def index(self) -> int:
#         """int: Logical (non-unique) index identifying this traffic light."""
#         return self.__index

#     @property
#     def direction(self) -> Side:
#         """Side: The cardinal direction this traffic light faces."""
#         return self.__direction

#     @property
#     def light(self) -> TrafficLightColour:
#         """TrafficLightColour: Current active signal colour of the traffic light."""
#         return self.__light

#     def change_light(self, colour: TrafficLightColour) -> None:
#         """Updates the active signal colour of the traffic light.

#         Args:
#             colour (TrafficLightColour): New traffic light colour to display.
#         """
#         self.__light = colour
        
        

# class VTL(TrafficLight):
#     """Vehicular Traffic Light (VTL) regulating vehicular flow on roads and crosswalks."""
#     def __init__(self, model, cell, direction, light = TrafficLightColour.YELLOW, index: int = 0):
#         super().__init__(model, cell, direction, light, index=index)
#         self.ETA: float | None = None
#         self.quantityETA: int = 0
#         self.ptl: PTL | None = None
        
#     def receiveETA(self, eta:float) -> None:
#         """Recibe el tiempo estimado de llegada."""
#         if self.ETA is None or eta < self.ETA:
#                 self.ETA = eta
#         self.quantityETA += 1
    
#     def checkOthers(self, others: list[VTL]) -> bool:
#         """Compara el ETA con los otros semaforos."""
#         if self.ETA is None:
#             return False
        
#         for vtl in others:
#             if vtl.index ==self.index or vtl.ETA is None:
#                 continue
#             if self.ETA == vtl.ETA:
#                 if self.quantityETA < vtl.quantityETA:
#                                 return False
#                 if self.quantityETA == vtl.quantityETA:
#                     if self.index > vtl.index:
#                         return False
                
#             if self.ETA > vtl.ETA:
#                 return False
            
#         return True
    

#     def change_state(self, others: list[VTL]) -> None:
#         """Cambia el color de self a verde o rojo"""
#         if self.ETA is None:
#             self.change_light(TrafficLightColour.YELLOW)
#         elif self.ptl is not None and self.ptl.light == TrafficLightColour.GREEN:
#             self.change_light(TrafficLightColour.RED)
#         elif self.checkOthers(others):
#             self.change_light(TrafficLightColour.GREEN)
#         else:
#             self.change_light(TrafficLightColour.RED)          
    
#     def resetETA(self) -> None:
#         """Resetea el estado, cada paso se vuelve a llamar esta funcion."""
#         self.ETA = None
#         self.quantityETA = 0
        


# class PTL(TrafficLight):
#     """Pedestrian Traffic Light (PTL) regulating pedestrian crossings on pavements."""
#     def __init__(self, model, cell, direction, vtl: VTL, light = TrafficLightColour.RED):
#         super().__init__(model, cell, direction, light)
#         #Para que tanto vtl como ptl se conozcan
#         self.vtl = vtl
#         vtl.ptl = self
#         self.ETA: float | None = None
#         self.quantityETA: int = 0
            
#     def receiveETA(self, eta: float) -> None:
#         """Recibe el eta de los peatones"""
#         if self.ETA is None or eta < self.ETA:
#             self.ETA = eta
#         self.quantityETA += 1

#     def checkVTL(self) -> bool:
#         """Compara con su semaforo vehicular para saber si se puede poner en verde"""
#         if self.ETA is None:
#             return False                      
#         if self.vtl.ETA is None:
#             return True                      
#         if self.ETA == self.vtl.ETA:
#             return self.quantityETA > self.vtl.quantityETA   
#         return self.ETA < self.vtl.ETA   
    
#     def change_state(self)-> None:
#         if self.checkVTL():
#             self.change_light(TrafficLightColour.GREEN)
#         else: 
#             self.change_light(TrafficLightColour.RED)
    
    
#     def resetETA(self) -> None:
#         """Resetea el estado, cada paso se vuelve a llamar esta funcion."""
#         self.ETA = None
#         self.quantityETA = 0    

"""Traffic light agent definitions (VTL and PTL) for the PR-City simulation."""


from __future__ import annotations


from typing import TYPE_CHECKING

from mesa.discrete_space import Cell, FixedAgent

if TYPE_CHECKING:
    from mesa.model import Model

from model.map.cells import Side, TrafficLightColour


class TrafficLight(FixedAgent):
    """Base immobile reactive traffic light agent fixed to a grid cell.

    Attributes:
        cell (Cell): Discrete grid cell to which the traffic light is permanently fixed.
    """

    __direction: Side
    __light: TrafficLightColour
    __index: int

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        index: int = 0,
    ) -> None:
        """Initialises a TrafficLight agent on a fixed cell.

        Args:
            model (Model): The Mesa model instance managing this agent.
            cell (Cell): The grid cell where the traffic light is installed.
            direction (Side): The direction the traffic light faces.
            light (TrafficLightColour, optional): Initial signal colour.
                Defaults to TrafficLightColour.YELLOW.
            index (int, optional): Logical (non-unique) traffic light index shared
                across lanes of the same physical signal. Defaults to 0.
        """
        super().__init__(model)
        self.cell = cell
        self.__direction = direction
        self.__light = light
        self.__index = index
        self.ETA: float | None = None
        self.quantityETA: int = 0

    @property
    def index(self) -> int:
        """int: Logical (non-unique) index identifying this traffic light."""
        return self.__index

    @property
    def direction(self) -> Side:
        """Side: The cardinal direction this traffic light faces."""
        return self.__direction

    @property
    def light(self) -> TrafficLightColour:
        """TrafficLightColour: Current active signal colour of the traffic light."""
        return self.__light

    def change_light(self, colour: TrafficLightColour) -> None:
        """Updates the active signal colour of the traffic light.

        Args:
            colour (TrafficLightColour): New traffic light colour to display.
        """
        self.__light = colour

    def receiveETA(self, eta:float) -> None:
            """Recibe el tiempo estimado de llegada."""
            if self.ETA is None or eta < self.ETA:
                    self.ETA = eta
            self.quantityETA += 1

    def resetETA(self) -> None:
        """Resetea el estado, cada paso se vuelve a llamar esta funcion."""
        self.ETA = None
        self.quantityETA = 0

    def detectProblem(self)-> bool:
        """Inicio de contract net, detecta si existen algun agente pidiendo el paso"""
        return self.ETA is not None 

    def SendContract(self, others:set[TrafficLight])-> list:
        """Envia la solicitud de contracto a los demas del grupo"""
        propuestas = []

        for traffic_light in others:
              propuesta = traffic_light.receiveContract(self)
              propuestas.append(propuesta)
        return propuestas

    def receiveContract (self, contratista: TrafficLight)-> dict:
         """Respuesta del contrato"""
         return {
              "agent": self,
              "contratista": contratista,
              "ETA": self.ETA,
              "quantityETA": self.quantityETA
         }

    def evaluateContracts(self, propuestas: list)-> TrafficLight:
         """Evalua quien le contesto y selecciona al contratado"""

         contratado = self 
         for propuesta in propuestas:
            agente = propuesta["agent"]
            eta = propuesta["ETA"]
            cantidad = propuesta["quantityETA"]

            if eta is None:
                continue

            if contratado.ETA is None:
                contratado = agente
                
            elif eta < contratado.ETA:
                 contratado = agente

            elif eta == contratado.ETA:
                 
                 if cantidad > contratado.quantityETA:
                      contratado = agente

                 elif cantidad == contratado.quantityETA:
                    if isinstance (agente, PTL) and isinstance (contratado, VTL):
                           contratado = agente
         return contratado

    def awardContract(self, aceptado: bool) -> None:
        """Aplica el contract net"""

        if aceptado:
            self.change_light(TrafficLightColour.GREEN)
        else:
            self.change_light(TrafficLightColour.RED)
            

class VTL(TrafficLight):
    """Vehicular Traffic Light (VTL) regulating vehicular flow on roads and crosswalks."""
    def __init__(self, model, cell, direction, light = TrafficLightColour.YELLOW, index: int = 0):
        super().__init__(model, cell, direction, light, index=index)
        self.ptls: set[PTL] = set()
    
    def checkOthers(self, others: list[VTL]) -> bool:
        """Compara el ETA con los otros semaforos."""
        if self.ETA is None:
            return False
        
        for vtl in others:
            if vtl.index ==self.index or vtl.ETA is None:
                continue
            if self.ETA == vtl.ETA:
                if self.quantityETA < vtl.quantityETA:
                                return False
                if self.quantityETA == vtl.quantityETA:
                    if self.index > vtl.index:
                        return False
                
            if self.ETA > vtl.ETA:
                return False
            
        return True
    
    def change_state(self, others: list[VTL]) -> None:
        """Cambia el color de self a verde o rojo"""
        return self.checkOthers(others)         
    
        


class PTL(TrafficLight):
    """Pedestrian Traffic Light (PTL) regulating pedestrian crossings on pavements."""
    def __init__(self, model, cell, direction, light = TrafficLightColour.RED, index: int = 0):
        super().__init__(model, cell, direction, light, index= index)
        #Para que tanto vtl como ptl se conozcan
        self.vtls: set[VTL] = set()

    