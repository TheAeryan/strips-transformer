;;; Ferry problem

(define (problem ferry-8c-plan-init-state-100-11)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 - car
          p0 p1 p2 p3 p4 p5 p6 - port)

(:init
    (empty)
    (at c0 p0)
    (at c1 p4)
    (at c2 p4)
    (at c3 p4)
    (at c4 p0)
    (at c5 p1)
    (at c6 p4)
    (at c7 p2)
    (at-ferry p5)
)

(:goal
    (and
        (at c0 p0)
        (at c1 p3)
        (at c2 p3)
        (at c3 p2)
        (at c4 p5)
        (at c5 p5)
        (at c6 p4)
        (at c7 p1)
    )
)
)
