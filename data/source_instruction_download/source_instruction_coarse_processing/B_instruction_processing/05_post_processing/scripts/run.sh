set -u

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
instruction_dir="${project_dir}/data/source_instruction_download"
image_dir="${project_dir}/data/source_image_download"

group_dir="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing"
module_dir="${group_dir}/05_post_processing"      # cd 去这儿，src/ 和 outputs/ 都在这
input_dir="${group_dir}/04_filter_instruction_llm/outputs"

cd "${module_dir}" || exit 1

MODE=$1
SUBSET=$2

if [ "$MODE" = "imgedit" ]; then
    if [ "$SUBSET" = "all" ]; then
        exec bash scripts/run_imgedit.sh run
    fi
    exec bash scripts/run_imgedit.sh run "$SUBSET"
fi

if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(sft preference multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
    elif [ "$MODE" = "omniedit_original" ]; then
        all_subsets=(original rewrite complex)
    fi
else
    all_subsets=("$SUBSET")
fi


if [ "$MODE" = "pico" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"
    
        # input file
        # Open Images 元数据 CSV：Flickr URL → ImageID，图片按 <ImageID>.jpg 落盘
        url_to_imageid_csv="${image_dir}/pico_download/data/train-images-boxable-with-rotation.csv"
        input_file="${input_dir}/${source_name}/pico/${sub}/hc_labeled.jsonl"
    
        # input images
        input_image_dir=${image_dir}"/pico_download/outputs/source_images"
    
        # 过滤字段
        image_key="src_image_ref"      # src 是 flickr 原照片，tgt 是 nano-banana 生成
        
        # output
        output_file=${module_dir}"/outputs/00_resolve_local_path/"${source_name}"/pico/"${SUBSET}"/hc_labeled.jsonl"

        # display
        echo "url_to_imageid_csv: "${url_to_imageid_csv}
        echo "input_file: "${input_file}
        echo "input_image_dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "output_file: "${output_file}

        # ---- 00 URL → 本地图片路径（扫 609MB CSV，约 30 秒）----
        python -m src.pico.resolve_local_path \
          --input_file "${input_file}" \
          --image_key "${image_key}" \
          --url_to_imageid_csv "${url_to_imageid_csv}" \
          --input_image_dir "${input_image_dir}" \
          --output_file "${output_file}"
          
    
        echo "output:"${output_file}

    done
elif [ "$MODE" = "gie" ]; then
    # gpt-image-edit-1.5m
    #   bash scripts/run.sh gie all
    #   bash scripts/run.sh gie ultraedit
    #   bash scripts/run.sh gie omniedit/complex
    #
    # SUBSET 直接传相对路径。omniedit 在 04 那边分 original/complex/rewrite
    # 三个子集（它本来就是三个 OmniEdit 变体），ultraedit 是平的。
    source_name="gpt-image-edit-1.5m"

    for sub in "${all_subsets[@]}"; do
        echo "[gie] ===== ${sub} ====="

        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # 图片只到 <数据集> 这一级，没有子集层 —— 下载时 make_need_tsv.py 的
        # GROUPS 把 omniedit 三个子集并成了一个 TSV（共用同一批 175 个分卷）。
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"

        output_file="${module_dir}/outputs/00_resolve_local_path/${source_name}/${sub}/hc_labeled.jsonl"

        echo "input_file: "${input_file}
        echo "input_image_dir: "${input_image_dir}
        echo "output_file: "${output_file}

        # ---- 00 tar 内相对路径 → 本地图片名（basename + .jpg，不用中转 CSV）----
        # 盘上缺的图会被 skip_missing 丢掉：GPT-Image-Edit 只重渲了 OmniEdit 的
        # 一部分条目，缺失集中在 attr_mod_color / obj_swap_joint_mask 等 task。
        python -m src.gie.resolve_local_path \
          --input_file "${input_file}" \
          --input_image_dir "${input_image_dir}" \
          --output_file "${output_file}"

        echo "output:"${output_file}
    done
elif [ "$MODE" = "omniedit_original" ]; then
    source_name="omniedit_original"
    input_image_dir="${image_dir}/omniedit_original_download"
    # Required official download-scope and image-reference index for B/05.
    # This file determines which UIDs are included and each record's image paths/side.
    links_file="${image_dir}/omniedit_original_download/outputs/manifests/omniedit_original/real_image_links.jsonl"
    input_root="${input_dir}/omniedit_original"
    output_root="${module_dir}/outputs/00_resolve_local_path/${source_name}"
    echo "[omniedit_original] ===== original rewrite complex ====="
    echo "input_root: "${input_root}
    echo "required official links/scope file: "${links_file}
    echo "output_root: "${output_root}
    if [ ! -s "${links_file}" ]; then
        echo "ERROR: required OmniEdit Original B/05 links/scope file is missing or empty: ${links_file}" >&2
        echo "This file defines the official downloaded UID set and image references; restore/regenerate it before running B/05." >&2
        exit 1
    fi
    python -B -u -m src.omniedit_original.resolve_local_path \
      --input-root "${input_root}" \
      --links-file "${links_file}" \
      --image-root "${input_image_dir}" \
      --output-root "${output_root}"

else
    # imgedit / interedit 的源图还没下载，下好之后在这儿加分支
    echo "Usage: $0 {pico|gie|omniedit_original} ..."
    echo "  $0 pico {sft|preference|multi-turn|all}"
    echo "  $0 gie  {ultraedit|omniedit/original|omniedit/complex|omniedit/rewrite|all}"
    echo "  $0 omniedit_original all"
    exit 1
fi




