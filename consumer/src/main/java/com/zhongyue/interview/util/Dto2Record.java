package com.zhongyue.interview.util;

import com.zhongyue.interview.data.Candidates;
import com.zhongyue.interview.data.Resume;
import com.zhongyue.interview.record.CandidateRecord;
import com.zhongyue.interview.record.InterViewRecord;

public class Dto2Record {
    public static InterViewRecord toInterViewDetails(Resume resume){
        return new InterViewRecord(
                resume.getId().toString(),
                resume.getName(),
                resume.getScore(),
                resume.getInterViewStatus().toString(),
                resume.getEvaluate(),
                resume.getEmail(),
                resume.getMp3Path(),
                resume.getInterviewEvaluate()
        );
    }

    public static CandidateRecord toCandidateRecord(Candidates candidates) {
        return new CandidateRecord(
                candidates.getId(),
                candidates.getName(),
                candidates.getCv(),
                candidates.getEmail(),
                candidates.getBirth(),
                candidates.getStatus().toString(),
                candidates.getPictureUrl());
    }
}
