package com.ajv.robotcontrol.data.repository

import android.content.Context
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.RobotJson

/**
 * Loads building floorplan JSON files from bundled assets or imported raw JSON strings.
 */
class FloorplanRepository(private val context: Context) {

    fun listBundledMaps(): List<String> {
        return context.assets.list("maps")
            ?.filter { it.endsWith(".json") }
            ?.sorted()
            ?: emptyList()
    }

    fun loadFromAssets(fileName: String = "edificio_demo.json"): FloorplanDto {
        val raw = context.assets.open("maps/$fileName").bufferedReader().use { it.readText() }
        return parseJson(raw)
    }

    fun parseJson(rawJson: String): FloorplanDto {
        return RobotJson.decodeFromString(FloorplanDto.serializer(), rawJson)
    }
}
