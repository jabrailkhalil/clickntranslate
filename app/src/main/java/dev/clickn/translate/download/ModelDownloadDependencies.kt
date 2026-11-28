package dev.clickn.translate.download

import dev.clickn.translate.data.MangaOcrModelPolicy

object ModelDownloadDependencies {
    fun directDependencies(spec: ModelDownloadSpec): List<ModelDownloadSpec> = when (spec.type) {
        ModelDownloadType.MANGA_OCR -> listOf(ModelDownloadSpec.paddle(MangaOcrModelPolicy.recommendedDetectorVersion))
        else -> emptyList()
    }

    fun expand(specs: List<ModelDownloadSpec>): List<ModelDownloadSpec> {
        val ordered = LinkedHashSet<ModelDownloadSpec>()
        fun include(artifact: ModelDownloadSpec) {
            if (artifact in ordered) return
            directDependencies(artifact).forEach(::include)
            ordered.add(artifact)
        }
        specs.forEach(::include)
        return ordered.toList()
    }

    /** WorkManager requests must not write the same model from independent workers. */
    fun independentRequests(specs: List<ModelDownloadSpec>): List<List<ModelDownloadSpec>> {
        val requests = ArrayList<LinkedHashSet<ModelDownloadSpec>>()
        for (spec in specs.distinct()) {
            val request = LinkedHashSet(expand(listOf(spec)))
            val existing = requests.iterator()
            while (existing.hasNext()) {
                val other = existing.next()
                if (other.any(request::contains)) {
                    request.addAll(other)
                    existing.remove()
                }
            }
            requests.add(request)
        }
        return requests.map { it.toList() }
    }
}

internal fun modelReadinessWithDependencies(
    spec: ModelDownloadSpec, checkArtifact: (ModelDownloadSpec) -> ModelReadiness,
): ModelReadiness {
    val requirements = ModelDownloadDependencies.directDependencies(spec)
    if (requirements.isEmpty()) return checkArtifact(spec)
    val states = ModelDownloadDependencies.expand(listOf(spec)).map(checkArtifact)
    return ModelReadiness(
        spec, installed = states.all { it.installed }, supported = states.all { it.supported },
        totalBytes = states.sumOf { it.totalBytes },
    )
}
