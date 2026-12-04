package com.ajv.robotcontrol.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class SetGoalCmd(
    val cmd: String = "SET_GOAL",
    val x: Double,
    val y: Double,
    val label: String
)

@Serializable
data class CancelGoalCmd(
    val cmd: String = "CANCEL_GOAL"
)

@Serializable
data class SetModeCmd(
    val cmd: String = "SET_MODE",
    val mode: String
)

@Serializable
data class ManualVelCmd(
    val cmd: String = "MANUAL_VEL",
    val linear: Double,
    val angular: Double
)

@Serializable
data class EStopCmd(
    val cmd: String = "E_STOP"
)

@Serializable
data class SetPoseCmd(
    val cmd: String = "SET_POSE",
    val x: Double,
    val y: Double,
    @SerialName("theta_deg") val thetaDeg: Double
)

@Serializable
data class ClearObstaclesCmd(
    val cmd: String = "CLEAR_OBSTACLES"
)
