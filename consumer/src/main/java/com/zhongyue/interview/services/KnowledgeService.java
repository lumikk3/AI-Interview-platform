package com.zhongyue.interview.services;

import com.zhongyue.interview.data.Knowledge;
import com.zhongyue.interview.repository.KnowledgeRepository;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
public class KnowledgeService {
    private final KnowledgeRepository knowledgeRepository;

    public KnowledgeService(KnowledgeRepository knowledgeRepository) {
        this.knowledgeRepository = knowledgeRepository;
    }

    public List<Knowledge> getQuestions(String language, String type, int limit) {
        return this.knowledgeRepository.findRandomRecords(language, type, limit);
    }
}
