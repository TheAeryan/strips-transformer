;;; Ferry problem

(define (problem ferry-5c-plan-init-state-100-59)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 - car
          p0 p1 p2 p3 p4 - port)

(:init
    (empty)
    (at c0 p0)
    (at c1 p0)
    (at c2 p0)
    (at c3 p4)
    (at c4 p2)
    (at-ferry p4)
)

(:goal
    (and
        (at c0 p0)
        (at c1 p0)
        (at c2 p0)
        (at c3 p0)
        (at c4 p3)
    )
)
)
