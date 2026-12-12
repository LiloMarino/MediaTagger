import { useClassifyTestPhoto } from '@/features/test/api'
import { ClassificationResult } from '@/features/test/ClassificationResult'
import { PhotoDropZone } from '@/features/test/PhotoDropZone'
import { ModelInUseCard } from '@/shared/components/ModelInUseCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Spinner } from '@/shared/components/ui/spinner'

export function TestPage() {
  const classify = useClassifyTestPhoto()

  return (
    <div className="flex flex-col gap-4">
      {/* Apresentação */}
      <p className="text-sm text-muted-foreground">
        Classifique uma foto como um grupo de uma só para conferir o modelo antes de um lote. A data
        da foto (EXIF) escolhe as tags de evento do calendário.
      </p>

      {/* Modelo em uso */}
      <ModelInUseCard />

      {/* Foto */}
      <PhotoDropZone disabled={classify.isPending} onPhoto={(file) => classify.mutate(file)} />

      {classify.isPending && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          Classificando. Se o servidor estiver carregando o modelo, pode levar alguns minutos.
        </p>
      )}
      {classify.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível classificar a foto</AlertTitle>
          <AlertDescription>{classify.error.message}</AlertDescription>
        </Alert>
      )}
      {classify.data && !classify.isPending && <ClassificationResult result={classify.data} />}
    </div>
  )
}
