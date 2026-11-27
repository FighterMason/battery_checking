<template>
  <el-image :src="url" :alt="alt" fit="contain" style="width: 100%; min-height: 80px"
            v-loading="!url" />
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { fetchImageUrl } from '../api'

// 授权图片加载：携带 JWT 获取 blob 后转 ObjectURL（下载必须授权，需求 §16.1-10）
const props = defineProps<{
  imageId: string
  variant: 'original' | 'thumbnail'
  alt?: string
}>()

const url = ref('')

onMounted(async () => {
  url.value = await fetchImageUrl(props.imageId, props.variant)
})
onBeforeUnmount(() => {
  if (url.value) URL.revokeObjectURL(url.value)
})
</script>
